using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace Xenobiology
{
    // =====================================================================================================================
    //  XENO_ROAD: long-distance dirt roads between settlements, with bridges and tunnels, and XENO_CARAVAN: merchants who
    //  walk them with pack beasts.
    //
    //  A road is a list of lat/lon control points (planned offline over the height map; Tools/roads/road_plan.py). At
    //  run time it is splined (Catmull-Rom on arc length), given a slight trodden-track wander, and laid on the live
    //  terrain in 256 m chunks around the active vessel only (built one per frame, refined against the terrain
    //  colliders as you come close, destroyed when you leave). Bridges and tunnels come from two places: the cfg (the
    //  planner's long jumps) and an analysis of the real PQS terrain along the road, run once per road in a coroutine and
    //  cached in PluginData: a short, deep dip gets a stone arch bridge or viaduct; a steep hump with enough cover gets a
    //  tunnel with two stone portals. Kerbals can't pass through a tunnel's terrain, so an EVA kerbal at a portal gets
    //  "Walk through the tunnel" (ModuleXenoSettlement), which puts them out at the other mouth.
    //
    //  Caravans keep a schedule (Planetarium time -> position along the road), so they are "somewhere on the road" even
    //  when nobody is looking; when the active vessel comes within 2.5 km of where one is, the merchant and the beasts are
    //  spawned there and walk the road (CreatureController.ThinkRoad), the merchant holding to the schedule, the beasts
    //  following at a fixed spacing. They vanish into tunnel mouths and town gates. A kerbal can trade with the merchant
    //  (the caravan's own XENO_MARKET) and the merchant stops while the trade window is open.
    // =====================================================================================================================

    public class RoadSpan { public int kind; public double s0, s1, z0, z1; public double depth; }   // kind 1 bridge, 2 tunnel

    public class RoadDef
    {
        public string name, bodyName, displayName = "", description = "", from, to;
        public string texture = "AveinaSystem/Models/Settlements/aveina_dirtpath", stoneTexture = "AveinaSystem/Models/Settlements/aveina_ashlar",
                      woodTexture = "AveinaSystem/Models/Settlements/aveina_fungwood", glowTexture = "AveinaSystem/Models/Settlements/aveina_glowcap";
        public float width = 3.6f, wander = 2.2f;
        public double[] la, lo, cum;
        public double length;
        public CelestialBody body;
        public readonly List<RoadSpan> spans = new List<RoadSpan>();
        public bool analysed;
        readonly List<int[]> cfgSpans = new List<int[]>();

        public static RoadDef Parse(ConfigNode n)
        {
            var r = new RoadDef { name = n.GetValue("name"), bodyName = n.GetValue("body"), from = n.GetValue("from"), to = n.GetValue("to") };
            r.displayName = n.GetValue("displayName") ?? r.name; r.description = n.GetValue("description") ?? "";
            n.TryGetValue("width", ref r.width); n.TryGetValue("wander", ref r.wander);
            if (n.HasValue("texture")) r.texture = n.GetValue("texture");
            if (n.HasValue("stoneTexture")) r.stoneTexture = n.GetValue("stoneTexture");
            if (n.HasValue("woodTexture")) r.woodTexture = n.GetValue("woodTexture");
            if (n.HasValue("glowTexture")) r.glowTexture = n.GetValue("glowTexture");
            var la = new List<double>(); var lo = new List<double>();
            foreach (string v in n.GetValues("p"))
            {
                var parts = v.Split(',');
                double a, b;
                if (parts.Length >= 2 && double.TryParse(parts[0].Trim(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out a)
                    && double.TryParse(parts[1].Trim(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out b)) { la.Add(a); lo.Add(b); }
            }
            r.la = la.ToArray(); r.lo = lo.ToArray();
            foreach (string kind in new[] { "BRIDGE", "TUNNEL" })
                foreach (ConfigNode sn in n.GetNodes(kind))
                {
                    int f = 0, t = 0; sn.TryGetValue("from", ref f); sn.TryGetValue("to", ref t);
                    r.cfgSpans.Add(new[] { kind == "BRIDGE" ? 1 : 2, f, t });
                }
            return r;
        }

        public bool Init()
        {
            body = FlightGlobals.Bodies.FirstOrDefault(b => b.bodyName == bodyName);
            if (body == null || la.Length < 2) return false;
            cum = new double[la.Length];
            for (int i = 1; i < la.Length; i++)
            {
                double n, e; Geo.Delta(body, la[i - 1], lo[i - 1], la[i], lo[i], out n, out e);
                cum[i] = cum[i - 1] + Math.Sqrt(n * n + e * e);
            }
            length = cum[cum.Length - 1];
            foreach (var cs in cfgSpans)
            {
                int a = Mathf.Clamp(cs[1], 0, la.Length - 1), b = Mathf.Clamp(cs[2], 0, la.Length - 1);
                if (b > a) spans.Add(new RoadSpan { kind = cs[0], s0 = cum[a], s1 = cum[b], z0 = double.NaN, z1 = double.NaN });
            }
            return true;
        }

        public RoadSpan SpanAt(double s, int kind = 0)
        {
            foreach (var sp in spans) if (s >= sp.s0 && s <= sp.s1 && (kind == 0 || sp.kind == kind)) return sp;
            return null;
        }

        int Seg(double s)
        {
            int lo_ = 0, hi = cum.Length - 1;
            while (hi - lo_ > 1) { int m = (lo_ + hi) / 2; if (cum[m] <= s) lo_ = m; else hi = m; }
            return lo_;
        }

        /// <summary>Spline point at arc length s (no wander).</summary>
        public void Raw(double s, out double lat, out double lon)
        {
            s = Math.Max(0, Math.Min(length, s));
            int i = Seg(s); int i0 = Math.Max(0, i - 1), i2 = Math.Min(la.Length - 1, i + 1), i3 = Math.Min(la.Length - 1, i + 2);
            double seg = cum[i2] - cum[i]; double t = seg > 1e-6 ? (s - cum[i]) / seg : 0;
            lat = CR(la[i0], la[i], la[i2], la[i3], t); lon = CR(lo[i0], lo[i], lo[i2], lo[i3], t);
        }

        static double CR(double p0, double p1, double p2, double p3, double t)
        {
            double t2 = t * t, t3 = t2 * t;
            return 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3);
        }

        /// <summary>The road's centre line at s: the spline, straightened across bridges and tunnels, with a slow
        /// lateral wander (a trodden track never follows a surveyor's line) fading out near towns and spans.</summary>
        public void PointAt(double s, out double lat, out double lon)
        {
            var sp = SpanAt(s);
            if (sp != null)
            {
                double a0, o0, a1, o1; Raw(sp.s0, out a0, out o0); Raw(sp.s1, out a1, out o1);
                double t = (s - sp.s0) / Math.Max(1e-6, sp.s1 - sp.s0);
                lat = a0 + (a1 - a0) * t; lon = o0 + (o1 - o0) * t; return;
            }
            Raw(s, out lat, out lon);
            if (wander <= 0) return;
            double fade = Math.Min(1.0, Math.Min(s, length - s) / 150.0);
            foreach (var q in spans) { double d = Math.Min(Math.Abs(s - q.s0), Math.Abs(s - q.s1)); fade = Math.Min(fade, d / 60.0); }
            if (fade <= 0) return;
            double w = wander * fade * (0.6 * Math.Sin(s / 61.0 + 0.7) + 0.4 * Math.Sin(s / 23.0 + 2.1));
            double la2, lo2; Raw(s + 1.0, out la2, out lo2);
            double n, e; Geo.Delta(body, lat, lon, la2, lo2, out n, out e);
            double L = Math.Sqrt(n * n + e * e); if (L < 1e-6) return;
            Geo.Offset(body, ref lat, ref lon, -e / L * w, n / L * w);           // to the right of the direction of travel
        }

        /// <summary>Nearest arc length to a point, searched coarsely over the control points then refined.</summary>
        public double Nearest(double lat, double lon, out double dist)
        {
            int best = 0; double bd = double.MaxValue;
            for (int i = 0; i < la.Length; i += 2)
            {
                double n, e; Geo.Delta(body, lat, lon, la[i], lo[i], out n, out e);
                double d = n * n + e * e; if (d < bd) { bd = d; best = i; }
            }
            double s0 = cum[Math.Max(0, best - 3)], s1 = cum[Math.Min(la.Length - 1, best + 3)];
            double bs = s0; bd = double.MaxValue;
            for (double s = s0; s <= s1; s += 4)
            {
                double a, o; PointAt(s, out a, out o);
                double n, e; Geo.Delta(body, lat, lon, a, o, out n, out e);
                double d = n * n + e * e; if (d < bd) { bd = d; bs = s; }
            }
            dist = Math.Sqrt(bd); return bs;
        }
    }

    public class CaravanDef
    {
        public string name, road, displayName = "a caravan", market, lifeform = "aveina_aveinai", merchantVariant = "merchant", beast = "aveina_velanth", note = "";
        public int beasts = 1; public float speed = 1.25f, dwell = 21600f, phase = 0f;
        public static CaravanDef Parse(ConfigNode n)
        {
            var c = new CaravanDef { name = n.GetValue("name"), road = n.GetValue("road"), market = n.GetValue("market") };
            if (n.HasValue("displayName")) c.displayName = n.GetValue("displayName");
            if (n.HasValue("lifeform")) c.lifeform = n.GetValue("lifeform");
            if (n.HasValue("merchantVariant")) c.merchantVariant = n.GetValue("merchantVariant");
            if (n.HasValue("beast")) c.beast = n.GetValue("beast");
            if (n.HasValue("note")) c.note = n.GetValue("note");
            n.TryGetValue("beasts", ref c.beasts); n.TryGetValue("speed", ref c.speed); n.TryGetValue("dwell", ref c.dwell); n.TryGetValue("phase", ref c.phase);
            return c;
        }
    }

    /// <summary>A caravan in this flight scene: its schedule, and its creatures while spawned.</summary>
    public class CaravanRun
    {
        public CaravanDef def; public RoadDef road;
        public CreatureController leader; public readonly List<CreatureController> members = new List<CreatureController>();
        public double lastAnnounce = -1e9;

        /// <summary>Where the schedule puts the caravan now: s along the road, travel direction, and whether it is on the
        /// road at all (it rests in a town at each end for `dwell` seconds).</summary>
        public bool Where(double ut, out double s, out int dir)
        {
            double move = road.length / Math.Max(0.2, def.speed), cycle = 2 * (move + def.dwell);
            double u = ((ut / cycle + def.phase) % 1.0 + 1.0) % 1.0 * cycle;
            dir = 1; s = 0;
            if (u < def.dwell) return false;
            u -= def.dwell;
            if (u < move) { s = u * def.speed; return true; }
            u -= move;
            dir = -1; s = road.length;
            if (u < def.dwell) return false;
            u -= def.dwell;
            s = road.length - u * def.speed; return true;
        }
        public bool Spawned { get { return leader != null; } }
    }

    /// <summary>Marks road geometry so terrain rays ignore it.</summary>
    public class RoadPiece : MonoBehaviour { public RoadDef road; public RoadSpan span; public bool portal; public Vector3d mouthOut; }

    [KSPAddon(KSPAddon.Startup.Flight, false)]
    public class XenoRoads : MonoBehaviour
    {
        public static XenoRoads Instance;
        public static readonly Dictionary<string, RoadDef> Roads = new Dictionary<string, RoadDef>();
        public static readonly List<CaravanDef> CaravanDefs = new List<CaravanDef>();
        static bool loaded;
        readonly List<CaravanRun> caravans = new List<CaravanRun>();

        const double ChunkLen = 256, Row = 3.0, BuildRange = 3000, KeepRange = 3800, SpanRange = 4500;
        class Chunk
        {
            public RoadDef road; public int idx; public GameObject go; public Mesh mesh;
            public double[] vla, vlo, valt; public bool[] onDeck; public int refines; public Vector3d refinedAt;
        }
        readonly Dictionary<string, Chunk> chunks = new Dictionary<string, Chunk>();
        readonly Dictionary<RoadSpan, GameObject> spanObjs = new Dictionary<RoadSpan, GameObject>();
        readonly Queue<KeyValuePair<RoadDef, int>> toBuild = new Queue<KeyValuePair<RoadDef, int>>();
        readonly HashSet<string> queued = new HashSet<string>();
        Material roadMat, stoneMat, woodMat, glowMat, voidMat;
        float timer;
        readonly RaycastHit[] hits = new RaycastHit[16];

        public static void Load()
        {
            if (loaded) return;
            loaded = true;
            foreach (ConfigNode n in GameDatabase.Instance.GetConfigNodes("XENO_ROAD"))
            {
                try { var r = RoadDef.Parse(n); if (!string.IsNullOrEmpty(r.name) && r.la.Length > 1) Roads[r.name] = r; }
                catch (Exception e) { XenoLog.Warn("XENO_ROAD: " + e.Message); }
            }
            foreach (ConfigNode n in GameDatabase.Instance.GetConfigNodes("XENO_CARAVAN"))
            {
                var c = CaravanDef.Parse(n);
                if (!string.IsNullOrEmpty(c.road)) CaravanDefs.Add(c);
            }
            if (Roads.Count > 0) XenoLog.Info(string.Format("Roads: {0} road(s), {1} caravan(s)", Roads.Count, CaravanDefs.Count));
        }

        void Start()
        {
            Instance = this;
            Load();
            foreach (var r in Roads.Values) if (r.body == null) r.Init();
            foreach (var c in CaravanDefs)
            {
                RoadDef r; if (!Roads.TryGetValue(c.road, out r) || r.body == null) { XenoLog.Warn("Caravan " + c.name + ": road " + c.road + " not found"); continue; }
                caravans.Add(new CaravanRun { def = c, road = r });
            }
        }

        void OnDestroy()
        {
            foreach (var c in caravans) Disband(c);
            if (Instance == this) Instance = null;
        }

        // ------------------------------------------------------------------ materials

        Material Mat(string shader, string tex, bool bump, float cutoff = -1f)
        {
            var sh = Shader.Find(shader) ?? Shader.Find("KSP/Diffuse");
            var m = new Material(sh);
            var t = GameDatabase.Instance.GetTexture(tex, false);
            if (t != null) m.mainTexture = t;
            if (bump && m.HasProperty("_BumpMap")) { var n = GameDatabase.Instance.GetTexture(tex + "_NRM", true); if (n != null) m.SetTexture("_BumpMap", n); }
            if (cutoff >= 0 && m.HasProperty("_Cutoff")) m.SetFloat("_Cutoff", cutoff);
            return m;
        }

        void Materials(RoadDef r)
        {
            if (roadMat != null) return;
            roadMat = Mat("KSP/Alpha/Cutoff Bumped", r.texture, true, 0.5f);
            stoneMat = Mat("KSP/Bumped", r.stoneTexture, true);
            woodMat = Mat("KSP/Bumped", r.woodTexture, true);
            glowMat = Mat("KSP/Emissive/Diffuse", r.glowTexture, false);
            if (glowMat.HasProperty("_Emissive")) { glowMat.SetTexture("_Emissive", glowMat.mainTexture); glowMat.SetColor("_EmissiveColor", Color.white); }
            voidMat = new Material(Shader.Find("KSP/Diffuse") ?? Shader.Find("Diffuse")); voidMat.color = new Color(0.02f, 0.02f, 0.025f);
        }

        // ------------------------------------------------------------------ main loop

        void Update()
        {
            Vessel v = FlightGlobals.ActiveVessel;
            if (v == null || Roads.Count == 0) return;
            for (int k = 0; k < 1 && toBuild.Count > 0; k++)                       // one chunk per frame
            {
                var kv = toBuild.Dequeue(); queued.Remove(Key(kv.Key, kv.Value));
                try { BuildChunk(kv.Key, kv.Value); } catch (Exception e) { XenoLog.Warn("Road chunk: " + e.Message); }
            }
            timer -= Time.deltaTime;
            if (timer > 0f) return;
            timer = 0.5f;
            CelestialBody b = v.mainBody;
            double vla = v.latitude, vlo = v.longitude;
            Vector3d vp = v.GetWorldPos3D();
            foreach (var r in Roads.Values)
            {
                if (r.body != b) { DropRoad(r); continue; }
                if (!r.analysed && !analysing) StartCoroutine(Analyse(r));
                double d; double s = r.Nearest(vla, vlo, out d);
                double alt = v.altitude - Geo.Terrain(b, vla, vlo);
                if (d > KeepRange + 1500 || alt > 2500) { DropRoad(r); continue; }
                Discover(r, d, v);
                if (!r.analysed) continue;                                         // bridges and tunnels first, then the tread
                int c0 = (int)Math.Floor((s - BuildRange) / ChunkLen), c1 = (int)Math.Floor((s + BuildRange) / ChunkLen);
                int last = (int)Math.Floor(r.length / ChunkLen);
                for (int c = Math.Max(0, c0); c <= Math.Min(last, c1); c++)
                {
                    string key = Key(r, c);
                    double cs = (c + 0.5) * ChunkLen, ca, co; r.PointAt(Math.Min(cs, r.length), out ca, out co);
                    double n, e; Geo.Delta(b, vla, vlo, ca, co, out n, out e);
                    double dc = Math.Sqrt(n * n + e * e) - ChunkLen * 0.5;
                    Chunk ch;
                    if (chunks.TryGetValue(key, out ch)) { if (dc < 700 && r.analysed) Refine(ch, vp); continue; }
                    if (dc < BuildRange && queued.Add(key)) toBuild.Enqueue(new KeyValuePair<RoadDef, int>(r, c));
                }
                foreach (var key in chunks.Keys.Where(k => chunks[k].road == r).ToList())
                {
                    var ch = chunks[key];
                    double cs = (ch.idx + 0.5) * ChunkLen, ca, co; r.PointAt(Math.Min(cs, r.length), out ca, out co);
                    double n, e; Geo.Delta(b, vla, vlo, ca, co, out n, out e);
                    if (Math.Sqrt(n * n + e * e) - ChunkLen * 0.5 > KeepRange) { if (ch.go != null) Destroy(ch.go); chunks.Remove(key); }
                }
                if (r.analysed)
                    foreach (var sp in r.spans)
                    {
                        double ma, mo; r.PointAt((sp.s0 + sp.s1) * 0.5, out ma, out mo);
                        double n, e; Geo.Delta(b, vla, vlo, ma, mo, out n, out e);
                        double dd = Math.Sqrt(n * n + e * e) - (sp.s1 - sp.s0) * 0.5;
                        GameObject go;
                        bool have = spanObjs.TryGetValue(sp, out go);
                        if (dd < SpanRange && !have) { try { spanObjs[sp] = sp.kind == 1 ? BuildBridge(r, sp) : BuildTunnel(r, sp); } catch (Exception ex) { XenoLog.Warn("Road span: " + ex); spanObjs[sp] = null; } }
                        else if (dd > SpanRange + 800 && have) { if (go != null) Destroy(go); spanObjs.Remove(sp); }
                    }
            }
            TickCaravans(v);
        }

        static string Key(RoadDef r, int c) { return r.name + "#" + c; }

        void DropRoad(RoadDef r)
        {
            foreach (var key in chunks.Keys.Where(k => chunks[k].road == r).ToList()) { if (chunks[key].go != null) Destroy(chunks[key].go); chunks.Remove(key); }
            foreach (var sp in r.spans) { GameObject go; if (spanObjs.TryGetValue(sp, out go)) { if (go != null) Destroy(go); spanObjs.Remove(sp); } }
        }

        void Discover(RoadDef r, double d, Vessel v)
        {
            if (d > 60 || v != FlightGlobals.ActiveVessel) return;
            var st = XenoTradeState.Instance; if (st == null) return;
            string k = "road:" + r.name;
            if (st.Get(k) > 0) return;
            st.Set(k, 1);
            string a = LairName(r.from), b = LairName(r.to);
            ScreenMessages.PostScreenMessage(string.Format("<color=#E0C890><b>{0}</b>: a trodden road between {1} and {2} ({3:F0} km). {4}</color>", r.displayName, a, b, r.length / 1000, r.description), 9f, ScreenMessageStyle.UPPER_CENTER);
        }

        static string LairName(string n) { LairDef d; return n != null && XenoDatabase.Lairs.TryGetValue(n, out d) ? d.displayName : n; }

        // ------------------------------------------------------------------ terrain analysis: bridges and tunnels

        bool analysing;
        IEnumerator Analyse(RoadDef r)
        {
            analysing = true;
            string cache = Path.Combine(KSPUtil.ApplicationRootPath, "GameData", "Xenobiology", "PluginData", "XenoRoads.cache");
            string sig = r.name + "|" + r.la.Length + "|" + r.length.ToString("F0") + "|v1";
            try
            {
                if (File.Exists(cache))
                    foreach (string line in File.ReadAllLines(cache))
                    {
                        if (!line.StartsWith(sig + "|")) continue;
                        foreach (string tok in line.Substring(sig.Length + 1).Split(';'))
                        {
                            var f = tok.Split(','); if (f.Length < 4) continue;
                            r.spans.Add(new RoadSpan { kind = int.Parse(f[0]), s0 = double.Parse(f[1], System.Globalization.CultureInfo.InvariantCulture), s1 = double.Parse(f[2], System.Globalization.CultureInfo.InvariantCulture), depth = double.Parse(f[3], System.Globalization.CultureInfo.InvariantCulture), z0 = double.NaN, z1 = double.NaN });
                        }
                        r.analysed = true;
                    }
            }
            catch (Exception e) { XenoLog.Warn("Road cache: " + e.Message); }
            if (r.analysed) { analysing = false; Report(r, "from cache"); yield break; }

            float t0 = Time.realtimeSinceStartup;
            const double ds = 10.0;
            int N = (int)(r.length / ds) + 1;
            var h = new double[N];
            for (int i = 0; i < N; i++)
            {
                double a, o; r.Raw(i * ds, out a, out o);
                h[i] = Geo.Terrain(r.body, a, o);
                if (i % 1500 == 1499) yield return null;
            }
            var found = new List<RoadSpan>();
            int edge = (int)(350 / ds);                               // no works right at the town gates
            for (int i = edge; i < N - edge; i++)
            {
                if (r.spans.Any(q => i * ds >= q.s0 - 40 && i * ds <= q.s1 + 40)) continue;
                double g1 = (h[i + 1] - h[i]) / ds;
                if (g1 < -0.07)                                        // the road starts down into a dip: bridge it?
                {
                    int bestJ = -1; double bestDepth = 0;
                    for (int j = i + 4; j < Math.Min(N - edge, i + 61); j++)
                    {
                        double L = (j - i) * ds, gr = Math.Abs(h[j] - h[i]) / L;
                        if (gr > 0.07) continue;
                        bool ok = true; double dep = 0;
                        for (int k = i + 1; k < j; k++) { double deck = h[i] + (h[j] - h[i]) * (k - i) / (j - i); if (h[k] > deck - 0.8) { ok = false; break; } dep = Math.Max(dep, deck - h[k]); }
                        if (!ok) continue;
                        if (dep > bestDepth + 2) { bestDepth = dep; bestJ = j; }
                    }
                    if (bestJ > 0 && bestDepth >= 14.0)
                    {
                        found.Add(new RoadSpan { kind = 1, s0 = i * ds, s1 = bestJ * ds, depth = bestDepth, z0 = double.NaN, z1 = double.NaN });
                        i = bestJ + 3; continue;
                    }
                }
                else if (g1 > 0.12)                                    // the road starts up a steep hump: tunnel through it?
                {
                    int bestJ = -1; double cover = 0;
                    for (int j = i + 15; j < Math.Min(N - edge, i + 121); j++)
                    {
                        double L = (j - i) * ds; if (Math.Abs(h[j] - h[i]) / L > 0.05) continue;
                        bool ok = true; double cv = 0, steep = 0;
                        for (int k = i + 1; k < j; k++)
                        {
                            double line = h[i] + (h[j] - h[i]) * (k - i) / (j - i);
                            if (h[k] < line + 3) { ok = false; break; }
                            cv = Math.Max(cv, h[k] - line); steep = Math.Max(steep, Math.Abs(h[k + 1] - h[k]) / ds);
                        }
                        if (!ok || steep < 0.14) continue;
                        if (cv >= 32 && (bestJ < 0 || j < bestJ)) { bestJ = j; cover = cv; break; }   // the shortest bore that clears the hill
                    }
                    if (bestJ > 0) { found.Add(new RoadSpan { kind = 2, s0 = i * ds, s1 = bestJ * ds, depth = cover, z0 = double.NaN, z1 = double.NaN }); i = bestJ + 3; continue; }
                }
            }
            r.spans.AddRange(found);
            r.spans.Sort((a, b) => a.s0.CompareTo(b.s0));
            r.analysed = true;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(cache));
                var lines = File.Exists(cache) ? File.ReadAllLines(cache).Where(l => !l.StartsWith(r.name + "|")).ToList() : new List<string>();
                lines.Add(sig + "|" + string.Join(";", found.Select(q => string.Format(System.Globalization.CultureInfo.InvariantCulture, "{0},{1:F1},{2:F1},{3:F1}", q.kind, q.s0, q.s1, q.depth)).ToArray()));
                File.WriteAllLines(cache, lines.ToArray());
            }
            catch (Exception e) { XenoLog.Warn("Road cache write: " + e.Message); }
            Report(r, string.Format("{0} samples in {1:F1} s", N, Time.realtimeSinceStartup - t0));
            // chunks built before the analysis knew nothing of the spans: rebuild them
            foreach (var key in chunks.Keys.Where(k => chunks[k].road == r).ToList()) { if (chunks[key].go != null) Destroy(chunks[key].go); chunks.Remove(key); }
            analysing = false;
        }

        void Report(RoadDef r, string how)
        {
            XenoLog.Info(string.Format("Road {0}: {1:F1} km, {2} bridge(s), {3} tunnel(s) ({4})", r.name, r.length / 1000, r.spans.Count(q => q.kind == 1), r.spans.Count(q => q.kind == 2), how));
            foreach (var q in r.spans) XenoLog.Info(string.Format("   {0} at {1:F0}-{2:F0} m: {3:F0} m long, {4} {5:F0} m", q.kind == 1 ? "bridge" : "tunnel", q.s0, q.s1, q.s1 - q.s0, q.kind == 1 ? "depth" : "cover", q.depth));
        }

        void SpanHeights(RoadDef r, RoadSpan sp)
        {
            if (!double.IsNaN(sp.z0)) return;
            double a, o; r.PointAt(sp.s0, out a, out o); sp.z0 = Geo.Terrain(r.body, a, o);
            r.PointAt(sp.s1, out a, out o); sp.z1 = Geo.Terrain(r.body, a, o);
        }

        // ------------------------------------------------------------------ the road surface

        GameObject Anchor(CelestialBody b, Vector3d world, Quaternion rot, string name)
        {
            var go = new GameObject(name);
            go.layer = 15;
            go.transform.position = world; go.transform.rotation = rot;
            go.transform.SetParent(b.pqsController != null ? b.pqsController.transform : b.transform, true);
            return go;
        }

        void BuildChunk(RoadDef r, int c)
        {
            string key = Key(r, c);
            if (chunks.ContainsKey(key)) return;
            Materials(r);
            double s0 = c * ChunkLen, s1 = Math.Min(r.length, (c + 1) * ChunkLen);
            if (s1 - s0 < 1) return;
            int rows = (int)Math.Ceiling((s1 - s0) / Row) + 1;
            const int cols = 7;                                         // skirt, 5 across the tread, skirt
            float[] us = { 0.4f, 0.09f, 0.3f, 0.5f, 0.7f, 0.91f, 0.6f };      // skirts take plain dirt from mid-texture (the alpha fringe went black)
            float[] xs = { -0.5f, -0.5f, -0.25f, 0f, 0.25f, 0.5f, 0.5f };
            float[] dz = { -0.45f, 0f, 0.02f, 0.035f, 0.02f, 0f, -0.45f };
            var ch = new Chunk { road = r, idx = c, vla = new double[rows * cols], vlo = new double[rows * cols], valt = new double[rows * cols], onDeck = new bool[rows] };
            var skip = new bool[rows];
            double cla, clo; r.PointAt((s0 + s1) * 0.5, out cla, out clo);
            var go = Anchor(r.body, r.body.GetWorldSurfacePosition(cla, clo, Geo.Terrain(r.body, cla, clo)), Quaternion.identity, "XenoRoad_" + key);
            go.AddComponent<RoadPiece>().road = r;
            for (int i = 0; i < rows; i++)
            {
                double s = Math.Min(s1, s0 + i * Row);
                var sp = r.SpanAt(s);
                if (sp != null && sp.kind == 2 && s > sp.s0 + 0.5 && s < sp.s1 - 0.5) { skip[i] = true; }
                double la, lo, la2, lo2; r.PointAt(s, out la, out lo); r.PointAt(Math.Min(r.length, s + 1.0), out la2, out lo2);
                if (s + 1.0 > r.length) { r.PointAt(s - 1.0, out la2, out lo2); la2 = 2 * la - la2; lo2 = 2 * lo - lo2; }
                double n, e; Geo.Delta(r.body, la, lo, la2, lo2, out n, out e); double L = Math.Max(1e-6, Math.Sqrt(n * n + e * e));
                double rn = -e / L, re = n / L;                          // to the right
                double deck = double.NaN;
                if (sp != null && sp.kind == 1) { SpanHeights(r, sp); deck = sp.z0 + (sp.z1 - sp.z0) * (s - sp.s0) / Math.Max(1e-6, sp.s1 - sp.s0); ch.onDeck[i] = true; }
                for (int k = 0; k < cols; k++)
                {
                    double x = xs[k] * r.width * (k == 0 || k == cols - 1 ? 1.06 : 1.0);
                    double vla = la, vlo = lo; Geo.Offset(r.body, ref vla, ref vlo, rn * x, re * x);
                    int vi = i * cols + k;
                    ch.vla[vi] = vla; ch.vlo[vi] = vlo;
                    ch.valt[vi] = double.IsNaN(deck) ? Geo.Terrain(r.body, vla, vlo) + 0.3 + dz[k] : deck + 0.04 + Math.Max(0, dz[k]);
                }
            }
            var verts = new Vector3[rows * cols]; var uv = new Vector2[rows * cols];
            for (int i = 0; i < rows; i++)
                for (int k = 0; k < cols; k++)
                {
                    int vi = i * cols + k;
                    verts[vi] = go.transform.InverseTransformPoint(r.body.GetWorldSurfacePosition(ch.vla[vi], ch.vlo[vi], ch.valt[vi]));
                    uv[vi] = new Vector2(us[k], (float)((s0 + i * Row) / (r.width * 1.4)));
                }
            var tris = new List<int>();
            for (int i = 0; i < rows - 1; i++)
            {
                if (skip[i] || skip[i + 1]) continue;
                for (int k = 0; k < cols - 1; k++)
                {
                    if ((ch.onDeck[i] || ch.onDeck[i + 1]) && (k == 0 || k == cols - 2)) continue;     // no skirts on a bridge deck
                    int a = i * cols + k, b = a + 1, cc = a + cols, d = cc + 1;
                    tris.Add(a); tris.Add(cc); tris.Add(b); tris.Add(b); tris.Add(cc); tris.Add(d);
                }
            }
            // which way is up in this frame decides the winding (the tread must face the sky)
            if (tris.Count >= 3)
            {
                Vector3 upL = go.transform.InverseTransformDirection((Vector3)(go.transform.position - r.body.position).normalized);
                Vector3 nrm = Vector3.Cross(verts[tris[1]] - verts[tris[0]], verts[tris[2]] - verts[tris[0]]);
                if (Vector3.Dot(nrm, upL) < 0) for (int q = 0; q < tris.Count; q += 3) { int tmp = tris[q + 1]; tris[q + 1] = tris[q + 2]; tris[q + 2] = tmp; }
            }
            var mesh = new Mesh { name = "road_" + key };
            mesh.vertices = verts; mesh.uv = uv; mesh.triangles = tris.ToArray();
            mesh.RecalculateNormals(); mesh.RecalculateTangents(); mesh.RecalculateBounds();
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.AddComponent<MeshRenderer>(); mr.sharedMaterial = roadMat; mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            ch.go = go; ch.mesh = mesh;
            chunks[key] = ch;
        }

        /// <summary>Close up, put the tread on the terrain colliders (what the wheels and boots actually stand on), so it
        /// neither floats over a hollow nor sinks under a bump the PQS height sample missed.</summary>
        void Refine(Chunk ch, Vector3d vp)
        {
            if (ch.go == null || ch.refines >= 6) return;
            if (ch.refines > 0 && (vp - ch.refinedAt).magnitude < 150) return;
            ch.refines++; ch.refinedAt = vp;
            var r = ch.road; var verts = ch.mesh.vertices; int cols = 7; int rows = verts.Length / cols; int moved = 0;
            float[] dz = { -0.45f, 0f, 0.02f, 0.035f, 0.02f, 0f, -0.45f };
            for (int i = 0; i < rows; i++)
            {
                if (ch.onDeck[i]) continue;
                for (int k = 0; k < cols; k++)
                {
                    int vi = i * cols + k;
                    Vector3d top = r.body.GetWorldSurfacePosition(ch.vla[vi], ch.vlo[vi], ch.valt[vi] + 40);
                    Vector3 down = -(Vector3)(top - r.body.position).normalized;
                    int n = Physics.RaycastNonAlloc(top, down, hits, 140f, 1 << 15, QueryTriggerInteraction.Ignore);
                    float best = float.MaxValue; Vector3 hp = Vector3.zero;
                    for (int q = 0; q < n; q++)
                    {
                        var col = hits[q].collider;
                        if (col == null || Geo.IsHitbox(col) || col.GetComponentInParent<RoadPiece>() != null || col.GetComponentInParent<LairInstance>() != null) continue;
                        if (hits[q].distance < best) { best = hits[q].distance; hp = hits[q].point; }
                    }
                    if (best == float.MaxValue) continue;
                    double g = r.body.GetAltitude(hp) + 0.2 + dz[k];   // Parallax displaces the drawn ground up to ~0.15 m above the collider
                    if (Math.Abs(g - ch.valt[vi]) < 0.03) continue;
                    ch.valt[vi] = g; moved++;
                    verts[vi] = ch.go.transform.InverseTransformPoint(r.body.GetWorldSurfacePosition(ch.vla[vi], ch.vlo[vi], g));
                }
            }
            if (moved == 0) { ch.refines = 6; return; }
            ch.mesh.vertices = verts; ch.mesh.RecalculateNormals(); ch.mesh.RecalculateBounds();
        }

        // ------------------------------------------------------------------ bridges

        class MB
        {
            public readonly List<Vector3> v = new List<Vector3>(); public readonly List<Vector2> uv = new List<Vector2>(); public readonly List<int> t = new List<int>();
            /// <summary>A double-sided quad (KSP's shaders cull back faces; procedural winding is then never a worry).</summary>
            public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d, float uscale = 0.4f)
            {
                float w = (b - a).magnitude * uscale, h = (d - a).magnitude * uscale;
                for (int side = 0; side < 2; side++)
                {
                    int i = v.Count; v.Add(a); v.Add(b); v.Add(c); v.Add(d);
                    uv.Add(new Vector2(0, 0)); uv.Add(new Vector2(w, 0)); uv.Add(new Vector2(w, h)); uv.Add(new Vector2(0, h));
                    if (side == 0) { t.Add(i); t.Add(i + 2); t.Add(i + 1); t.Add(i); t.Add(i + 3); t.Add(i + 2); }
                    else { t.Add(i); t.Add(i + 1); t.Add(i + 2); t.Add(i); t.Add(i + 2); t.Add(i + 3); }
                }
            }
            /// <summary>Axis-aligned box in the local frame (x right, y up, z along the bridge).</summary>
            public void Box(Vector3 lo, Vector3 hi, float us = 0.4f)
            {
                Vector3 p000 = lo, p100 = new Vector3(hi.x, lo.y, lo.z), p010 = new Vector3(lo.x, hi.y, lo.z), p110 = new Vector3(hi.x, hi.y, lo.z);
                Vector3 p001 = new Vector3(lo.x, lo.y, hi.z), p101 = new Vector3(hi.x, lo.y, hi.z), p011 = new Vector3(lo.x, hi.y, hi.z), p111 = hi;
                Quad(p000, p100, p110, p010, us); Quad(p101, p001, p011, p111, us);          // ends
                Quad(p001, p000, p010, p011, us); Quad(p100, p101, p111, p110, us);          // sides
                Quad(p010, p110, p111, p011, us); Quad(p001, p101, p100, p000, us);          // top, bottom
            }
            public GameObject Make(GameObject parent, string name, Material m)
            {
                if (v.Count == 0) return null;
                var go = new GameObject(name); go.layer = 15; go.transform.SetParent(parent.transform, false);
                var mesh = new Mesh { name = name };
                if (v.Count > 65000) mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
                mesh.SetVertices(v); mesh.SetUVs(0, uv); mesh.SetTriangles(t, 0);
                mesh.RecalculateNormals(); mesh.RecalculateTangents(); mesh.RecalculateBounds();
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                go.AddComponent<MeshRenderer>().sharedMaterial = m;
                return go;
            }
        }

        /// <summary>A stone bridge laid straight across the span: a single arch for a short gap, otherwise an arcaded
        /// viaduct (piers every ~16-22 m, a semicircular-ish arch between each pair, spandrels filled to the deck) with
        /// parapets, a cobbled deck, abutment wing walls and a glowcap lantern at each end. Piers run down to the real
        /// ground under each one; deep gaps get a second, lower tier of relieving arches between the piers.</summary>
        GameObject BuildBridge(RoadDef r, RoadSpan sp)
        {
            Materials(r);
            SpanHeights(r, sp);
            CelestialBody b = r.body;
            double a0, o0, a1, o1; r.PointAt(sp.s0, out a0, out o0); r.PointAt(sp.s1, out a1, out o1);
            Vector3d w0 = b.GetWorldSurfacePosition(a0, o0, sp.z0), w1 = b.GetWorldSurfacePosition(a1, o1, sp.z1);
            Vector3 fwd = (Vector3)(w1 - w0); float L = fwd.magnitude; fwd /= L;
            Vector3 up = Vector3.ProjectOnPlane((Vector3)(((w0 + w1) * 0.5) - b.position).normalized, fwd).normalized;
            var root = Anchor(b, w0, Quaternion.LookRotation(fwd, up), "XenoBridge_" + r.name + "_" + (int)sp.s0);
            var rp = root.AddComponent<RoadPiece>(); rp.road = r; rp.span = sp;
            float W = r.width + 1.4f, hw = W * 0.5f;
            var stone = new MB();
            Func<float, float> ground = z =>
            {
                Vector3d wp = root.transform.TransformPoint(new Vector3(0, 0, z));
                double la = b.GetLatitude(wp), lo = b.GetLongitude(wp);
                Vector3d g = b.GetWorldSurfacePosition(la, lo, Geo.Terrain(b, la, lo));
                return root.transform.InverseTransformPoint(g).y;
            };
            const float deckT = 0.7f;
            // deck slab, cobbles, parapets with a coping
            stone.Box(new Vector3(-hw, -deckT, -2f), new Vector3(hw, 0f, L + 2f));
            for (int s = -1; s <= 1; s += 2)
            {
                float x0 = s < 0 ? -hw : hw - 0.4f, x1 = s < 0 ? -hw + 0.4f : hw;
                stone.Box(new Vector3(x0, 0f, -2f), new Vector3(x1, 0.95f, L + 2f));
                stone.Box(new Vector3(x0 - 0.06f, 0.95f, -2f), new Vector3(x1 + 0.06f, 1.1f, L + 2f));
            }
            // arches and piers
            int nArch = L <= 34 ? 1 : Math.Max(2, Mathf.RoundToInt(L / 19f));
            float bay = L / nArch, pierW = nArch == 1 ? 0f : Mathf.Clamp(bay * 0.18f, 2.0f, 3.4f);
            float span = bay - pierW, rad = span * 0.5f;
            float minGround = 0f;
            var pierZ = new List<float>();
            for (int i = 1; i < nArch; i++) pierZ.Add(i * bay);
            float spring = -deckT - rad * 0.92f - 0.6f;                                      // springing line: the arches' crowns sit under the deck
            for (int i = 0; i < nArch; i++)
            {
                float zc = (i + 0.5f) * bay, za = zc - rad, zb = zc + rad;
                float gMid = ground(zc); minGround = Mathf.Min(minGround, gMid);
                float sp_ = Mathf.Max(spring, gMid + 1.0f);                                  // shallow dips: a flatter arch over the ground
                float rise = Mathf.Max(0.8f, Mathf.Min(rad * 0.92f, -deckT - 0.35f - sp_));
                const int segs = 12;
                for (int k = 0; k < segs; k++)
                {
                    float t0 = Mathf.PI * k / segs, t1 = Mathf.PI * (k + 1) / segs;
                    float zA = zc - rad * Mathf.Cos(t0), zB = zc - rad * Mathf.Cos(t1);
                    float yA = sp_ + rise * Mathf.Sin(t0), yB = sp_ + rise * Mathf.Sin(t1);
                    // soffit (the underside of the arch), across the full width
                    stone.Quad(new Vector3(hw, yA, zA), new Vector3(-hw, yA, zA), new Vector3(-hw, yB, zB), new Vector3(hw, yB, zB));
                    // spandrel faces both sides: from the arch up to the deck underside
                    stone.Quad(new Vector3(-hw, yA, zA), new Vector3(-hw, -deckT, zA), new Vector3(-hw, -deckT, zB), new Vector3(-hw, yB, zB));
                    stone.Quad(new Vector3(hw, yB, zB), new Vector3(hw, -deckT, zB), new Vector3(hw, -deckT, zA), new Vector3(hw, yA, zA));
                    // voussoir band standing proud on both faces
                    float vy = 0.55f;
                    stone.Quad(new Vector3(-hw - 0.08f, yA, zA), new Vector3(-hw - 0.08f, yB, zB), new Vector3(-hw - 0.08f, yB + vy, zB), new Vector3(-hw - 0.08f, yA + vy, zA));
                    stone.Quad(new Vector3(hw + 0.08f, yA + vy, zA), new Vector3(hw + 0.08f, yB + vy, zB), new Vector3(hw + 0.08f, yB, zB), new Vector3(hw + 0.08f, yA, zA));
                }
                // piers at each side of the arch (the abutment ends are solid walls down to the ground)
                foreach (float zp in new[] { za, zb })
                {
                    bool end = zp < 0.5f || zp > L - 0.5f;
                    float zz0 = end ? (zp < 0.5f ? -2.5f : L - 0.01f) : zp - pierW * 0.5f, zz1 = end ? (zp < 0.5f ? 0.01f : L + 2.5f) : zp + pierW * 0.5f;
                    if (!end && zp > zc) continue;                                       // each pier once (from the arch on its left)
                    float g = Mathf.Min(ground(zz0), ground(zz1)) - 3f;
                    stone.Box(new Vector3(-hw - (end ? 0.2f : 0.25f), g, zz0), new Vector3(hw + (end ? 0.2f : 0.25f), sp_ + 0.2f, zz1));
                    if (!end) stone.Box(new Vector3(-hw - 0.4f, sp_ - 0.35f, zz0 - 0.2f), new Vector3(hw + 0.4f, sp_ + 0.05f, zz1 + 0.2f));   // impost course
                    if (!end && sp_ - g > 26f)                                                // a tall pier: a relieving arch tier halfway down
                    {
                        float yt = g + (sp_ - g) * 0.45f;
                        stone.Box(new Vector3(-hw - 0.45f, yt - 0.4f, zz0 - 0.3f), new Vector3(hw + 0.45f, yt, zz1 + 0.3f));
                    }
                }
            }
            if (nArch > 1)
                foreach (float zp in pierZ)
                {   // the deep-gap tier: a strut arch between neighbouring piers at the pier's mid height
                    float g = ground(zp) - 3f;
                    if (spring - g < 26f) continue;
                    float yt = g + (spring - g) * 0.45f;
                    stone.Box(new Vector3(-hw * 0.7f, yt - 1.2f, zp - bay + pierW * 0.5f), new Vector3(hw * 0.7f, yt, zp - pierW * 0.5f));
                }
            // wing walls at both ends, angled into the banks
            for (int e = 0; e < 2; e++)
            {
                float zEnd = e == 0 ? -2f : L + 2f, dir = e == 0 ? -1f : 1f;
                for (int s = -1; s <= 1; s += 2)
                {
                    float x = s * (hw + 0.25f);
                    for (int k = 0; k < 4; k++)
                    {
                        float z0_ = zEnd + dir * k * 1.5f, z1_ = zEnd + dir * (k + 1) * 1.5f;
                        float top = 1.0f - k * 0.3f;
                        stone.Box(new Vector3(Mathf.Min(x, x + s * k * 0.5f) - 0.25f, ground(z0_) - 1.5f, Mathf.Min(z0_, z1_)), new Vector3(Mathf.Max(x, x + s * k * 0.5f) + 0.25f, top, Mathf.Max(z0_, z1_)));
                    }
                }
            }
            // lantern posts at the four corners
            var glow = new MB(); var post = new MB();
            foreach (float zz in new[] { -1.4f, L + 1.4f })
                for (int s = -1; s <= 1; s += 2)
                {
                    float x = s * (hw - 0.2f);
                    post.Box(new Vector3(x - 0.1f, 1.1f, zz - 0.1f), new Vector3(x + 0.1f, 2.6f, zz + 0.1f));
                    post.Box(new Vector3(x - 0.3f, 2.55f, zz - 0.3f), new Vector3(x + 0.3f, 2.63f, zz + 0.3f));
                    glow.Box(new Vector3(x - 0.2f, 2.05f, zz - 0.2f), new Vector3(x + 0.2f, 2.55f, zz + 0.2f), 1.5f);
                }
            stone.Make(root, "bridge_stone", stoneMat);
            post.Make(root, "bridge_posts", woodMat);
            glow.Make(root, "bridge_glow", glowMat);
            // colliders: the deck you walk and drive on, and the parapets that keep you on it
            var bc = root.AddComponent<BoxCollider>(); bc.center = new Vector3(0, -deckT * 0.5f, L * 0.5f); bc.size = new Vector3(W, deckT, L + 4f);
            for (int s = -1; s <= 1; s += 2) { var pc = root.AddComponent<BoxCollider>(); pc.center = new Vector3(s * (hw - 0.2f), 0.55f, L * 0.5f); pc.size = new Vector3(0.4f, 1.1f, L + 4f); }
            XenoLog.Info(string.Format("Road {0}: bridge at {1:F0} m built ({2:F0} m, {3} arch(es), {4:F0} m above the lowest ground)", r.name, sp.s0, L, nArch, -minGround));
            return root;
        }

        // ------------------------------------------------------------------ tunnels

        /// <summary>Two stone portals facing out of the hill, with a dark bore behind each arch, wing walls and lanterns.</summary>
        GameObject BuildTunnel(RoadDef r, RoadSpan sp)
        {
            Materials(r);
            SpanHeights(r, sp);
            var holder = new GameObject("XenoTunnel_" + r.name + "_" + (int)sp.s0);
            holder.transform.SetParent(r.body.pqsController != null ? r.body.pqsController.transform : r.body.transform, false);
            for (int e = 0; e < 2; e++)
            {
                double sPort = e == 0 ? sp.s0 : sp.s1, sIn = e == 0 ? sp.s0 + 5 : sp.s1 - 5;
                double la, lo, la2, lo2; r.PointAt(sPort, out la, out lo); r.PointAt(sIn, out la2, out lo2);
                double z = Geo.Terrain(r.body, la, lo);
                Vector3d wp = r.body.GetWorldSurfacePosition(la, lo, z), win = r.body.GetWorldSurfacePosition(la2, lo2, Geo.Terrain(r.body, la2, lo2));
                Vector3 upv = (Vector3)(wp - r.body.position).normalized;
                Vector3 outward = Vector3.ProjectOnPlane((Vector3)(wp - win), upv).normalized;   // facing out of the hill, along the road
                var go = Anchor(r.body, wp, Quaternion.LookRotation(outward, upv), "portal");
                go.transform.SetParent(holder.transform, true);
                var rp = go.AddComponent<RoadPiece>(); rp.road = r; rp.span = sp; rp.portal = true;
                double ola, olo, ola2, olo2; r.PointAt(e == 0 ? sp.s1 : sp.s0, out ola, out olo); r.PointAt(e == 0 ? sp.s1 + 6 : sp.s0 - 6, out ola2, out olo2);
                rp.mouthOut = new Vector3d(ola2, olo2, 0);                                  // where you come out (lat, lon)
                var st = new MB(); var dark = new MB(); var glow = new MB(); var wood = new MB();
                float ow = 2.2f, spring = 3.0f;                                              // opening half-width and springing height
                // the facade: jambs, a solid head above the arch, a cornice; it stands 1.6 m deep and runs into the ground
                st.Box(new Vector3(-6.5f, -3f, -1.6f), new Vector3(-ow, spring, 0f)); st.Box(new Vector3(ow, -3f, -1.6f), new Vector3(6.5f, spring, 0f));
                st.Box(new Vector3(-6.5f, spring + ow + 0.9f, -1.6f), new Vector3(6.5f, 8.4f, 0f));
                st.Box(new Vector3(-7.0f, 8.4f, -1.9f), new Vector3(7.0f, 8.9f, 0.3f));
                const int segs = 10;
                for (int k = 0; k < segs; k++)
                {
                    float t0 = Mathf.PI * k / segs, t1 = Mathf.PI * (k + 1) / segs;
                    Vector3 iA = new Vector3(-ow * Mathf.Cos(t0), spring + ow * Mathf.Sin(t0), 0), iB = new Vector3(-ow * Mathf.Cos(t1), spring + ow * Mathf.Sin(t1), 0);
                    Vector3 oA = iA + (iA - new Vector3(0, spring, 0)).normalized * 0.9f, oB = iB + (iB - new Vector3(0, spring, 0)).normalized * 0.9f;
                    st.Quad(new Vector3(oA.x, oA.y, 0.15f), new Vector3(oB.x, oB.y, 0.15f), new Vector3(iB.x, iB.y, 0.15f), new Vector3(iA.x, iA.y, 0.15f));   // voussoir ring
                    st.Quad(new Vector3(iA.x, iA.y, 0.15f), new Vector3(iB.x, iB.y, 0.15f), new Vector3(iB.x, iB.y, -8f), new Vector3(iA.x, iA.y, -8f));        // the vault running in
                    // fill between the ring and the square head
                    float topY = spring + ow + 0.9f;
                    st.Quad(new Vector3(oA.x, oA.y, 0.01f), new Vector3(oA.x, topY, 0.01f), new Vector3(oB.x, topY, 0.01f), new Vector3(oB.x, oB.y, 0.01f));
                }
                for (int s = -1; s <= 1; s += 2) st.Quad(new Vector3(s * ow, -0.5f, s < 0 ? -8f : 0.15f), new Vector3(s * ow, -0.5f, s < 0 ? 0.15f : -8f), new Vector3(s * ow, spring, s < 0 ? 0.15f : -8f), new Vector3(s * ow, spring, s < 0 ? -8f : 0.15f));
                dark.Quad(new Vector3(ow, -0.5f, -8f), new Vector3(-ow, -0.5f, -8f), new Vector3(-ow, spring + ow, -8f), new Vector3(ow, spring + ow, -8f));   // the black throat
                dark.Quad(new Vector3(-ow, -0.3f, -0.2f), new Vector3(ow, -0.3f, -0.2f), new Vector3(ow, -0.3f, -8f), new Vector3(-ow, -0.3f, -8f));
                // wing walls stepping down into the cutting
                for (int s = -1; s <= 1; s += 2)
                    for (int k = 0; k < 4; k++)
                    {
                        float x = s * (6.5f + k * 1.2f), top = 7.5f - k * 1.8f;
                        st.Box(new Vector3(x - 0.6f, -3f, 0.2f + k * 1.6f - 1.6f), new Vector3(x + 0.6f, top, 0.2f + k * 1.6f));
                    }
                // lanterns on brackets either side of the mouth
                for (int s = -1; s <= 1; s += 2)
                {
                    float x = s * (ow + 1.2f);
                    wood.Box(new Vector3(x - 0.07f, 3.2f, 0f), new Vector3(x + 0.07f, 3.34f, 0.7f));
                    glow.Box(new Vector3(x - 0.22f, 2.55f, 0.45f), new Vector3(x + 0.22f, 3.15f, 0.89f), 1.5f);
                }
                st.Make(go, "portal_stone", stoneMat); dark.Make(go, "portal_dark", voidMat); glow.Make(go, "portal_glow", glowMat); wood.Make(go, "portal_iron", woodMat);
                for (int s = -1; s <= 1; s += 2) { var bc = go.AddComponent<BoxCollider>(); bc.center = new Vector3(s * (ow + 2.15f), 2.7f, -0.8f); bc.size = new Vector3(4.3f, 11.4f, 1.6f); }
                var top_ = go.AddComponent<BoxCollider>(); top_.center = new Vector3(0, 7.0f, -0.8f); top_.size = new Vector3(13f, 3.8f, 1.6f);
            }
            XenoLog.Info(string.Format("Road {0}: tunnel at {1:F0} m built ({2:F0} m bore)", r.name, sp.s0, sp.s1 - sp.s0));
            return holder;
        }

        /// <summary>The portal an EVA kerbal is standing at (within 9 m of its mouth), if any.</summary>
        public RoadPiece PortalNear(Vector3d p)
        {
            foreach (var go in spanObjs.Values)
            {
                if (go == null) continue;
                foreach (var rp in go.GetComponentsInChildren<RoadPiece>())
                    if (rp.portal && (rp.transform.position + rp.transform.forward * 2f - (Vector3)p).magnitude < 9f) return rp;
            }
            return null;
        }

        /// <summary>Walks a kerbal through the bore and out of the far mouth.</summary>
        public void ThroughTunnel(Vessel k, RoadPiece rp)
        {
            CelestialBody b = rp.road.body;
            double la = rp.mouthOut.x, lo = rp.mouthOut.y;
            double g = Geo.Terrain(b, la, lo);
            k.SetPosition(b.GetWorldSurfacePosition(la, lo, g + 0.9));
            foreach (Part p in k.parts) if (p.Rigidbody != null) { p.Rigidbody.velocity = Vector3.zero; p.Rigidbody.angularVelocity = Vector3.zero; }
            float len = (float)(rp.span.s1 - rp.span.s0);
            ScreenMessages.PostScreenMessage(string.Format("<color=#C8B08A>{0} feels along the wall for {1:F0} m of dark, cold rock, and comes out blinking at the far mouth.</color>", k.vesselName, len), 6f, ScreenMessageStyle.UPPER_CENTER);
        }

        // ------------------------------------------------------------------ caravans

        void TickCaravans(Vessel v)
        {
            var sp = XenoSpawner.Instance; if (sp == null) return;
            double ut = Planetarium.GetUniversalTime();
            Vector3d vp = v.GetWorldPos3D();
            foreach (var c in caravans)
            {
                if (c.road.body != v.mainBody) { Disband(c); continue; }
                double s; int dir;
                bool onRoad = c.Where(ut, out s, out dir);
                if (c.Spawned)
                {
                    c.members.RemoveAll(m => m == null);
                    if (c.leader == null || !sp.Creatures.Contains(c.leader)) { Disband(c); continue; }
                    double ls = c.leader.roadS;
                    var span = c.road.SpanAt(ls, 2);
                    bool gone = (c.leader.WorldPos - vp).magnitude > KeepRange || ls <= 2 || ls >= c.road.length - 2 || (span != null && ls > span.s0 + 3 && ls < span.s1 - 3);
                    if (gone) Disband(c);
                    continue;
                }
                if (!onRoad || c.road.SpanAt(s, 2) != null) continue;
                double la, lo; c.road.PointAt(s, out la, out lo);
                if ((c.road.body.GetWorldSurfacePosition(la, lo, Geo.Terrain(c.road.body, la, lo)) - vp).magnitude > 2500) continue;
                Spawn(c, s, dir);
            }
        }

        void Spawn(CaravanRun c, double s, int dir)
        {
            var sp = XenoSpawner.Instance;
            LifeformDef md, bd;
            if (!XenoDatabase.Lifeforms.TryGetValue(c.def.lifeform, out md)) return;
            XenoDatabase.Lifeforms.TryGetValue(c.def.beast, out bd);
            CelestialBody b = c.road.body;
            double la, lo; c.road.PointAt(s, out la, out lo);
            var made = sp.SpawnGroup(md, b, la, lo, 1, c.def.merchantVariant);
            if (made.Count == 0) return;
            var leader = made[0];
            Join(leader, c, null, s, dir, 0f);
            c.leader = leader; c.members.Add(leader);
            for (int k = 1; k <= c.def.beasts && bd != null; k++)
            {
                double ss = s - dir * 4.8 * k; if (ss < 0 || ss > c.road.length) break;
                c.road.PointAt(ss, out la, out lo);
                var bm = sp.SpawnGroup(bd, b, la, lo, 1, null);
                if (bm.Count == 0) break;
                Join(bm[0], c, leader, ss, dir, 4.8f * k);
                c.members.Add(bm[0]);
            }
            double ut = Planetarium.GetUniversalTime();
            if (ut - c.lastAnnounce > 3600)
            {
                c.lastAnnounce = ut;
                ScreenMessages.PostScreenMessage(string.Format("<color=#E0C890>{0} is on {1}, heading for {2}.{3}</color>", c.def.displayName, c.road.displayName,
                    LairName(dir > 0 ? c.road.to : c.road.from), string.IsNullOrEmpty(c.def.note) ? "" : " " + c.def.note), 7f, ScreenMessageStyle.UPPER_CENTER);
            }
            XenoLog.Info(string.Format("Caravan {0}: on {1} at {2:F0} m heading {3}, {4} member(s)", c.def.name, c.road.name, s, dir > 0 ? "out" : "back", c.members.Count));
        }

        static void Join(CreatureController cc, CaravanRun c, CreatureController leader, double s, int dir, float gap)
        {
            cc.caravan = c; cc.roadS = s; cc.roadDir = dir; cc.caravanLeader = leader; cc.caravanGap = gap;
            double la, lo, la2, lo2; c.road.PointAt(s, out la, out lo); c.road.PointAt(s + dir * 3, out la2, out lo2);
            cc.heading = Geo.Bearing(c.road.body, la, lo, la2, lo2);
        }

        void Disband(CaravanRun c)
        {
            var sp = XenoSpawner.Instance;
            foreach (var m in c.members)
            {
                if (m == null || m.Ridden) { if (m != null) m.caravan = null; continue; }
                if (sp != null) sp.Creatures.Remove(m);
                Destroy(m.gameObject);
            }
            c.members.Clear(); c.leader = null;
        }

        /// <summary>The caravan merchant nearest to p within `range` metres, and the caravan's market.</summary>
        public CreatureController CaravanMerchant(Vector3d p, double range, out CaravanRun run)
        {
            run = null; CreatureController best = null; double bd = range;
            foreach (var c in caravans)
            {
                if (c.leader == null) continue;
                double d = (c.leader.WorldPos - p).magnitude;
                if (d < bd) { bd = d; best = c.leader; run = c; }
            }
            return best;
        }
    }

    public partial class CreatureController
    {
        public CaravanRun caravan;
        public double roadS; public int roadDir = 1;
        public CreatureController caravanLeader; public float caravanGap;
        float roadTimer;

        /// <summary>Walking a road with a caravan: the merchant keeps to the schedule (hurrying to catch up after a stop),
        /// the beasts keep their places behind; all steer for a point a few metres ahead on the road.</summary>
        void ThinkRoad(float dt)
        {
            var road = caravan.road;
            if (state == CreatureState.Sleep) Enter(CreatureState.Idle);
            roadTimer -= dt;
            if (roadTimer <= 0f)
            {   // where am I along the road (search around the last known place)
                roadTimer = 0.4f;
                double best = roadS, bd = double.MaxValue;
                for (double s = roadS - 12; s <= roadS + 12; s += 1.5)
                {
                    double a, o; road.PointAt(s, out a, out o);
                    double n, e; Geo.Delta(body, lat, lon, a, o, out n, out e);
                    double d = n * n + e * e; if (d < bd) { bd = d; best = s; }
                }
                roadS = Math.Max(0, Math.Min(road.length, best));
            }
            float spd;
            if (caravanLeader == null)
            {
                double want, ds; int dir;
                spd = caravan.def.speed;
                if (caravan.Where(Planetarium.GetUniversalTime(), out want, out dir))
                {
                    ds = (want - roadS) * roadDir;
                    if (ds > 10) spd *= 1.35f; else if (ds < -10) spd = 0f;
                }
            }
            else
            {
                if (caravanLeader.caravan == null) { caravan = null; return; }
                double ds = (caravanLeader.roadS - roadDir * caravanGap - roadS) * roadDir;
                float ls = Mathf.Max(caravan.def.speed, caravanLeader.speed);
                spd = ds > 2.0 ? ls * 1.25f : ds < 0.4 ? 0f : ls;
            }
            double la, lo; road.PointAt(roadS + roadDir * 5.0, out la, out lo);
            double tgt = Geo.Bearing(body, lat, lon, la, lo);
            if (spd < 0.05f)
            {
                if (state != CreatureState.Idle) Enter(CreatureState.Idle);
                targetSpeed = 0f; targetHeading = tgt;
                return;
            }
            if (state != CreatureState.Wander) state = CreatureState.Wander;
            targetHeading = tgt; targetSpeed = spd;
        }
    }
}
