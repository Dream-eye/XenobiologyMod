using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Keeps Parallax Continued's terrain scatters (kelp, grass, rocks, trees) off a lair site, by adding a
    /// Parallax "PQSMod_MapDecalVertexRemoveScatter" to the body's PQS at runtime. This is the mod Parallax itself uses
    /// to keep trees off the KSC; it normally comes from a Kopernicus config, but lair sites are chosen per save, so
    /// here it is built in code. No hard dependency: without Parallax this does nothing.
    /// The mask texture is white (scatters allowed) with a black disc (blocked), as in Parallax's kscMask.
    /// </summary>
    public static class ParallaxCompat
    {
        static Type decalType;
        static bool looked;
        static readonly HashSet<string> done = new HashSet<string>();

        static Type DecalType()
        {
            if (looked) return decalType;
            looked = true;
            foreach (var la in AssemblyLoader.loadedAssemblies)
            {
                if (la.assembly == null) continue;
                var t = la.assembly.GetType("Parallax.PQS_Mods.PQSMod_MapDecalVertexRemoveScatter", false);
                if (t != null) { decalType = t; break; }
            }
            if (decalType != null) XenoLog.Info("Parallax found: lairs can clear terrain scatters");
            return decalType;
        }

        /// <summary>Every scatter name Parallax has for this body (kelp, grass, trees...).</summary>
        static List<string> ScatterNames(CelestialBody b, Type decal)
        {
            var names = new List<string>();
            try
            {
                Type cl = decal.Assembly.GetType("Parallax.ConfigLoader");
                var dict = cl.GetField("parallaxScatterBodies", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static).GetValue(null) as IDictionary;
                if (dict == null) return names;
                foreach (DictionaryEntry e in dict)
                {
                    if ((e.Key as string) != b.name) continue;
                    object body = e.Value;
                    foreach (string field in new[] { "fastScatters", "scatters" })
                    {
                        var f = body.GetType().GetField(field, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                        var coll = f != null ? f.GetValue(body) : null;
                        IEnumerable items = coll is IDictionary ? (IEnumerable)((IDictionary)coll).Values : coll as IEnumerable;
                        if (items == null) continue;
                        foreach (object s in items)
                        {
                            if (s == null) continue;
                            var nf = s.GetType().GetField("scatterName", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                            string n = nf != null ? nf.GetValue(s) as string : null;
                            if (!string.IsNullOrEmpty(n) && !names.Contains(n)) names.Add(n);
                        }
                    }
                }
            }
            catch (Exception ex) { XenoLog.Warn("Parallax scatter list: " + ex.Message); }
            return names;
        }

        /// <summary>White (scatters allowed) with a black disc of radius discFraction (blocked), soft edge edgeFraction wide.</summary>
        static Texture2D Mask(float discFraction, float edgeFraction, int N = 512)
        {
            var tex = new Texture2D(N, N, TextureFormat.RGBA32, false);
            tex.wrapMode = TextureWrapMode.Clamp;
            var px = new Color32[N * N];
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++)
                {
                    float dx = (x + 0.5f) / N * 2f - 1f, dy = (y + 0.5f) / N * 2f - 1f;
                    float r = Mathf.Sqrt(dx * dx + dy * dy);
                    float k = Mathf.Clamp01((r - discFraction) / Mathf.Max(edgeFraction, 1e-4f));    // thinning grass at the rim
                    byte c = (byte)(k * 255);
                    px[y * N + x] = new Color32(c, c, c, 255);
                }
            tex.SetPixels32(px); tex.Apply(false, false);
            return tex;
        }

        static readonly Dictionary<string, PQSMod> masks = new Dictionary<string, PQSMod>();

        /// <summary>
        /// Parallax lets only ONE PQSMod_MapDecalVertexRemoveScatter claim a terrain quad. A decal claims every quad whose
        /// centre lies within inclusionAngle = 4 * atan(radius / R) of its centre; if a second decal claims the same quad
        /// Parallax raises "Critical Parallax Error: Multiple MapDecalVertexRemoveScatter mods on the same quad" for every
        /// quad built there. That happened at the KSC: the Kerbin coral reef was placed 6.9 km off the KSC, and its 2.5 km
        /// decal (claim zone 10 km) overlapped Parallax's own KSC decal (1.4 km, claim zone 5.6 km).
        /// Returns the largest decal radius (at most `wanted`) whose claim zone stays clear of every other such decal on
        /// this PQS, or 0 if that would be smaller than the area to clear. `blocker` names the decal that forced a change.
        /// </summary>
        static double FitBesideOtherDecals(PQS pqs, Type t, Vector3d dir, double wanted, double clearM, out string blocker)
        {
            blocker = null;
            const BindingFlags BF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
            double R = pqs.radius;
            double room = double.MaxValue;
            try
            {
                foreach (Component c in pqs.GetComponentsInChildren(t, true))
                {
                    var m = c as PQSMod;
                    if (m == null || !m.modEnabled) continue;
                    Vector3d np = (Vector3d)t.GetField("normalisedPosition", BF).GetValue(m);
                    if (np.sqrMagnitude < 0.5) np = ((Vector3d)(Vector3)t.GetField("position", BF).GetValue(m)).normalized;
                    if (np.sqrMagnitude < 0.5) continue;
                    double incl = (double)t.GetField("inclusionAngle", BF).GetValue(m);
                    if (incl <= 0) incl = 4.0 * Math.Atan((double)t.GetField("radius", BF).GetValue(m) / R);
                    double sep = Math.Acos(Math.Max(-1.0, Math.Min(1.0, Vector3d.Dot(dir, np))));
                    double left = sep - incl;
                    if (left < room) { room = left; blocker = m.name; }
                }
            }
            catch (Exception ex) { XenoLog.Info("Parallax decal overlap check: " + (ex.InnerException ?? ex).Message); return wanted; }
            if (4.0 * Math.Atan(wanted / R) < room) { blocker = null; return wanted; }
            double fit = room > 0 ? R * Math.Tan(room * 0.9 / 4.0) : 0;           // 10% margin
            return fit >= clearM * 1.05 ? fit : 0;
        }

        /// <summary>
        /// Parallax decides which scatters a quad may grow once, when the quad's ScatterSystemQuadData is created
        /// (it looks the quad up in PQSMod_MapDecalVertexRemoveScatter.maskedScattersPerQuad). Quads that were already
        /// built when our mask appeared - e.g. loading a save parked in the town - keep their grass. So: run the mask
        /// over every live quad near the site and rebuild the scatter data of those it covers. Cheap when nothing changed.
        /// </summary>
        public static int Refresh(CelestialBody b, string id, bool diagnose = false)
        {
            PQSMod mod;
            if (b == null || decalType == null || !masks.TryGetValue(b.name + "/" + id, out mod) || mod == null) return 0;
            try
            {
                const BindingFlags SF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
                Type sc = decalType.Assembly.GetType("Parallax.ScatterComponent");
                var dict = sc != null ? sc.GetField("scatterQuadData", SF).GetValue(null) as IDictionary : null;
                var masked = decalType.GetField("maskedScattersPerQuad", SF).GetValue(null) as IDictionary;
                if (dict == null || masked == null) return 0;
                var onDestroyed = sc.GetMethod("OnQuadDestroyed", SF); var onBuilt = sc.GetMethod("OnQuadVisibleBuilt", SF);
                var keys = new List<PQ>(); foreach (DictionaryEntry e in dict) if (e.Key is PQ) keys.Add((PQ)e.Key);
                int n = 0;
                foreach (PQ q in keys)
                {
                    if (q == null || q.sphereRoot != mod.sphere) continue;
                    if (!masked.Contains(q)) mod.OnQuadPreBuild(q);
                    if (!masked.Contains(q) || masked[q] != (object)mod) continue;
                    object data = dict.Contains(q) ? dict[q] : null;
                    if (data == null) continue;
                    var bf = data.GetType().GetField("blockMapPQSMod");
                    if (bf != null && bf.GetValue(data) == (object)mod) continue;      // already built with the mask
                    onDestroyed.Invoke(null, new object[] { q }); onBuilt.Invoke(null, new object[] { q }); n++;
                }
                if (n > 0) XenoLog.Info("Parallax: re-scattered " + n + " quad(s) under the " + id + " mask");
                if (diagnose) Diagnose(b, id, mod, dict, masked);
                return n;
            }
            catch (Exception ex) { XenoLog.Warn("Parallax refresh: " + (ex.InnerException ?? ex).Message); return 0; }
        }


        /// <summary>One-off report of what Parallax is doing under a lair's mask (logged when a kerbal first walks into the town).</summary>
        static void Diagnose(CelestialBody b, string id, PQSMod mod, IDictionary dict, IDictionary masked)
        {
            try
            {
                const BindingFlags BF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                double radius = (double)decalType.GetField("radius", BF).GetValue(mod);
                double incl = (double)decalType.GetField("inclusionAngle", BF).GetValue(mod);
                Vector3d np = (Vector3d)decalType.GetField("normalisedPosition", BF).GetValue(mod);
                var tex = decalType.GetField("colorMapT2D", BF).GetValue(mod) as Texture2D;
                string texInfo = tex == null ? "none" : tex.width + "x" + tex.height + " centre " + SafePixel(tex, 0.5f) + " edge " + SafePixel(tex, 0.99f);
                int quads = 0, near = 0, mine = 0, other = 0, none = 0, built = 0, reading = 0, scat = 0;
                foreach (DictionaryEntry e in dict)
                {
                    PQ q = e.Key as PQ; if (q == null || q.sphereRoot != mod.sphere) continue;
                    quads++;
                    double ang = Math.Acos(Math.Max(-1, Math.Min(1, Vector3d.Dot(q.positionPlanetRelative, np))));
                    if (ang > incl) continue;
                    near++;
                    if (!masked.Contains(q)) none++; else if (masked[q] == (object)mod) mine++; else other++;
                    object data = e.Value; if (data == null) continue;
                    var bf = data.GetType().GetField("blockMapPQSMod", BF);
                    if (bf != null && bf.GetValue(data) == (object)mod) built++;
                    var qs = data.GetType().GetField("quadScatters", BF);
                    var list = qs != null ? qs.GetValue(data) as IList : null;
                    if (list != null) foreach (object sd in list)
                    {
                        scat++;
                        var rb = sd.GetType().GetField("readBlockMap", BF);
                        if (rb != null && (bool)rb.GetValue(sd)) reading++;
                    }
                }
                XenoLog.Info(string.Format("Parallax mask {0}: enabled {1}, radius {2:F0} m, inclusion {3:F5} rad, mask {4}; scatter quads on {5}: {6}, near the site {7} " +
                    "(masked by this {8}, by another mask {9}, unmasked {10}; built with this mask {11}); scatter layers there {12}, reading the mask {13}",
                    id, mod.modEnabled, radius, incl, texInfo, b.name, quads, near, mine, other, none, built, scat, reading));
            }
            catch (Exception ex) { XenoLog.Info("Parallax mask diagnosis: " + (ex.InnerException ?? ex).Message); }
        }

        static string SafePixel(Texture2D t, float f)
        {
            try { return t.GetPixelBilinear(f, 0.5f).r.ToString("F2"); } catch { return "n/a (not readable)"; }
        }

        static Type burstPQS, burstMod; static bool burstLooked;

        /// <summary>
        /// BurstPQS replaces the PQS quad build with its own job system and copies the PQS mod list into a
        /// BatchPQS once, when the planet is set up. A mod appended to pqs.mods afterwards is never run, so
        /// Parallax never hears about the masked quads and the grass grows through the town. Add the mask's
        /// BurstPQS adapter to BatchPQS.mods as well (its OnQuadPreBuild forwards to the mod's own).
        /// </summary>
        static void RegisterWithBurstPQS(PQS pqs, PQSMod mod)
        {
            if (!burstLooked)
            {
                burstLooked = true;
                foreach (var la in AssemblyLoader.loadedAssemblies)
                {
                    if (la.assembly == null) continue;
                    burstPQS = burstPQS ?? la.assembly.GetType("BurstPQS.BatchPQS", false);
                    burstMod = burstMod ?? la.assembly.GetType("BurstPQS.BatchPQSMod", false);
                }
            }
            if (burstPQS == null || burstMod == null) return;
            const BindingFlags BF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
            try
            {
                object batch = pqs.GetComponent(burstPQS);
                if (batch == null)
                {
                    var get = burstPQS.GetMethod("Get", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static, null, new[] { typeof(PQS) }, null);
                    if (get != null) batch = get.Invoke(null, new object[] { pqs });
                }
                if (batch == null) { XenoLog.Info("BurstPQS: no BatchPQS on " + pqs.name); return; }
                var create = burstMod.GetMethod("Create", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                object adapter = create != null ? create.Invoke(null, new object[] { mod }) : null;
                if (adapter == null) { XenoLog.Warn("BurstPQS: no adapter for the scatter mask"); return; }
                try { burstMod.GetMethod("OnSetup", BF).Invoke(adapter, null); }
                catch (TargetInvocationException ex) { XenoLog.Info("BurstPQS: mask adapter setup: " + (ex.InnerException ?? ex).Message + " (only its debug view needs it)"); }
                var f = burstPQS.GetField("mods", BF);
                var old = f.GetValue(batch) as Array;
                int n = old != null ? old.Length : 0;
                Array arr = Array.CreateInstance(burstMod, n + 1);
                if (old != null) Array.Copy(old, arr, n);
                arr.SetValue(adapter, n);
                f.SetValue(batch, arr);
                XenoLog.Info("BurstPQS: scatter mask registered with BatchPQS (" + (n + 1) + " batch mods)");
            }
            catch (Exception ex) { XenoLog.Warn("BurstPQS: could not register the scatter mask: " + (ex.InnerException ?? ex).Message); }
        }

        static void RebuildQuads(PQS pqs)
        {
            if (burstPQS != null)
            {
                object batch = pqs.GetComponent(burstPQS);
                var m = burstPQS.GetMethod("RebuildActiveQuads", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                if (batch != null && m != null)
                {
                    try { m.Invoke(batch, null); return; }
                    catch (Exception ex) { XenoLog.Info("BurstPQS rebuild: " + (ex.InnerException ?? ex).Message); }
                }
            }
            pqs.RebuildSphere();
        }

        /// <summary>Clear scatters within radiusM of (lat, lon). Returns true if a mask was added.</summary>
        public static bool ClearAround(CelestialBody b, string id, double lat, double lon, double radiusM, Vessel v)
        {
            if (b == null || b.pqsController == null || !done.Add(b.name + "/" + id)) return false;
            Type t = DecalType();
            if (t == null) return false;
            try
            {
                PQS pqs = b.pqsController;
                var names = ScatterNames(b, t);
                if (names.Count == 0) { XenoLog.Info("Parallax: no scatters on " + b.name); return false; }
                double decalR0 = Math.Max(radiusM * 1.15, Math.Max(2500.0, b.Radius * 0.004));
                string squeezed;
                decalR0 = FitBesideOtherDecals(pqs, t, b.GetRelSurfaceNVector(lat, lon).normalized, decalR0, radiusM, out squeezed);
                if (decalR0 <= 0)
                {
                    XenoLog.Info("Parallax: no scatter mask for " + id + " - it is too close to " + squeezed +
                        " (Parallax allows one scatter-removing decal per terrain quad); scatters there are left alone");
                    return false;
                }
                var go = new GameObject("XenoScatterMask_" + id);
                go.transform.SetParent(pqs.transform, false);
                var mod = (PQSMod)go.AddComponent(t);
                const BindingFlags BF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                // Parallax tests "inside the decal" with acos(dot(dir, centre)) in 32-bit floats, which cannot resolve angles
                // below ~3.5e-4 rad (260 m on Aveina). A town-sized decal (250 m) sat right at that limit, so most grass passed
                // the test as "outside" and grew through the towns. Make the decal at least 2.5 km and draw the town's blocked
                // disc in the middle of the texture at its true size.
                // ...unless that would overlap another decal (see FitBesideOtherDecals), in which case it is shrunk.
                double decalR = decalR0;
                if (squeezed != null)
                    XenoLog.Info(string.Format("Parallax: {0}'s scatter mask shrunk to {1:F0} m so it does not overlap {2}", id, decalR, squeezed));
                float disc = (float)(radiusM / decalR), edge = (float)(Math.Min(25.0, radiusM * 0.15) / decalR);
                t.GetField("blockedScatters", BF).SetValue(mod, names);
                t.GetField("radius", BF).SetValue(mod, decalR);
                t.GetField("position", BF).SetValue(mod, (Vector3)b.GetRelSurfaceNVector(lat, lon));
                t.GetField("angle", BF).SetValue(mod, 0f);
                // Older Parallax builds take a Texture2D here; current ones take a KSP MapSO
                // (KSP.log: "Object of type 'UnityEngine.Texture2D' cannot be converted to type 'MapSO'").
                var cmField = t.GetField("colorMap", BF);
                Texture2D maskTex = Mask(disc, edge, 1024);
                if (typeof(MapSO).IsAssignableFrom(cmField.FieldType))
                {
                    // RGBA, not Greyscale: Parallax builds the GPU mask with MapSO.CompileRGBA(), which always reads
                    // 4 bytes a pixel - a 1-byte greyscale map came out scrambled (the cause of grass in the towns).
                    var map = ScriptableObject.CreateInstance<MapSO>();
                    map.CreateMap(MapSO.MapDepth.RGBA, maskTex);
                    cmField.SetValue(mod, map);
                    var t2d = t.GetField("colorMapT2D", BF);                  // and hand the shader our texture directly
                    if (t2d != null) t2d.SetValue(mod, maskTex);
                }
                else cmField.SetValue(mod, maskTex);
                mod.sphere = pqs;
                mod.modEnabled = true;
                mod.order = 99998;
                mod.OnSetup();
                // append it to the PQS mod list so OnQuadPreBuild registers the quads it covers
                var fMods = typeof(PQS).GetField("mods", BF); var fCount = typeof(PQS).GetField("modCount", BF);
                var list = new List<PQSMod>((fMods.GetValue(pqs) as PQSMod[]) ?? new PQSMod[0]);
                list.Add(mod);
                fMods.SetValue(pqs, list.ToArray());
                fCount.SetValue(pqs, list.Count);
                RegisterWithBurstPQS(pqs, mod);
                masks[b.name + "/" + id] = mod;
                XenoLog.Info(string.Format("Parallax: cleared {0} scatter type(s) within {1:F0} m of {2} ({3})", names.Count, radiusM, id, string.Join(", ", names.ToArray())));
                // quads already built near the site won't have seen the mask: rebuild them if we're close
                if (v != null)
                {
                    Vector3d site = b.GetWorldSurfacePosition(lat, lon, 0);
                    if ((v.GetWorldPos3D() - site).magnitude < 30000) Refresh(b, id);
                }
                return true;
            }
            catch (Exception ex) { XenoLog.Warn("Could not add a Parallax scatter mask: " + ex.Message); return false; }
        }
    }
}
