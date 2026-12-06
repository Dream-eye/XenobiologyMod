using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// XENO_HIVE { }: a living structure that houses a hive species. Placed by the same deterministic territory cells as
    /// XENO_FEATURE (a hive field is always where it was), drawn from a .mu model, solid (layer-15 colliders: kerbals and
    /// wheels stand on it, creatures walk over it), and destructible (BDArmory weapons, blasts, rams). While alive it keeps
    /// a resident population around it; a vessel that lands nearby raises the alarm and waves pour out of its exits
    /// (spawn_## transforms in the model) at the intruder. Destroyed hives stay destroyed for the save.
    ///
    ///   name, body, displayName, biomes
    ///   chance = 0.8            chance a territory cell holds a hive field
    ///   minCount, maxCount      hives per field;  fieldRadius = 800 (m)
    ///   viewDistance = 9000     loaded/visible within this of the active vessel
    ///   sink = 1.5              metres sunk into the ground;  scaleMin / scaleMax
    ///   hp = 120000, armor = 0.4, armorMM = 60
    ///   alarmRadius = 600       a landed vessel (or kerbal on foot) inside this raises the alarm
    ///   alarmMessage = ...
    ///   waveInterval = 25, maxWaves = 6
    ///   residentRange = 2000    residents appear when the active vessel comes within this
    ///   destroyScience = 20     science for each hive destroyed
    ///   dormantIf = species     if that lifeform is extinct, the hive is dead quiet (no residents, no waves)
    ///   rearmTime = 240         seconds after an alarm ends before the hive can send its waves again
    ///   spacing = 70            minimum distance between hives of one field (metres, x scale)
    ///   maxSlope = 0.4          max rise/run under the footprint (cliffs, mound flanks): steeper sites move to the
    ///                           flattest of a few nearby spots, or are left empty
    ///   MODEL { path = ...  weight = 1 }                     one or more; picked per hive
    ///   RESIDENT { lifeform = x  count = 6, 12  leash = 120  chance = 1 }
    ///   WAVE { lifeform = x  count = 8, 14  every = 1 }     every = n: only every n-th wave
    /// </summary>
    public class HiveDef
    {
        public string name, body, displayName, alarmMessage = "", dormantIf = "";
        public string[] biomes = new string[0];
        public float chance = 0.8f, fieldRadius = 800f, viewDistance = 9000f, sink = 1.5f, scaleMin = 0.85f, scaleMax = 1.25f;
        public int minCount = 1, maxCount = 3, maxWaves = 6;
        public float hp = 120000f, armor = 0.4f, armorMM = 60f, alarmRadius = 600f, waveInterval = 25f, residentRange = 2000f, destroyScience = 20f;
        public float rearmTime = 240f, spacing = 70f;     // waves refill this long after an alarm ends; min distance between hives of a field (x scale)
        public float maxSlope = 0.4f;                     // rise/run across the footprint; steeper sites are moved to the flattest spot nearby or dropped
        public readonly List<KeyValuePair<string, float>> models = new List<KeyValuePair<string, float>>();
        public readonly List<HiveGroup> residents = new List<HiveGroup>(), waves = new List<HiveGroup>();
        public CelestialBody celestialBody;

        public bool InBiome(string biome)
        {
            if (biomes.Length == 0) return true;
            string b = XenoDatabase.NormBiome(biome);
            for (int i = 0; i < biomes.Length; i++) if (biomes[i] == b) return true;
            return false;
        }

        public static HiveDef Parse(ConfigNode n)
        {
            var h = new HiveDef();
            h.name = n.GetValue("name"); h.body = n.GetValue("body");
            if (string.IsNullOrEmpty(h.name) || string.IsNullOrEmpty(h.body)) return null;
            h.displayName = n.GetValue("displayName") ?? h.name;
            n.TryGetValue("chance", ref h.chance); n.TryGetValue("minCount", ref h.minCount); n.TryGetValue("maxCount", ref h.maxCount);
            n.TryGetValue("fieldRadius", ref h.fieldRadius); n.TryGetValue("viewDistance", ref h.viewDistance); n.TryGetValue("sink", ref h.sink);
            n.TryGetValue("scaleMin", ref h.scaleMin); n.TryGetValue("scaleMax", ref h.scaleMax);
            n.TryGetValue("hp", ref h.hp); n.TryGetValue("armor", ref h.armor); n.TryGetValue("armorMM", ref h.armorMM);
            n.TryGetValue("alarmRadius", ref h.alarmRadius); n.TryGetValue("alarmMessage", ref h.alarmMessage);
            n.TryGetValue("waveInterval", ref h.waveInterval); n.TryGetValue("maxWaves", ref h.maxWaves);
            n.TryGetValue("residentRange", ref h.residentRange); n.TryGetValue("destroyScience", ref h.destroyScience);
            n.TryGetValue("dormantIf", ref h.dormantIf); n.TryGetValue("rearmTime", ref h.rearmTime); n.TryGetValue("spacing", ref h.spacing); n.TryGetValue("maxSlope", ref h.maxSlope);
            h.maxCount = Math.Max(h.minCount, h.maxCount); h.scaleMax = Mathf.Max(h.scaleMin, h.scaleMax); h.armor = Mathf.Clamp01(h.armor);
            foreach (ConfigNode m in n.GetNodes("MODEL"))
            {
                string p = m.GetValue("path"); float w = 1f; m.TryGetValue("weight", ref w);
                if (!string.IsNullOrEmpty(p)) h.models.Add(new KeyValuePair<string, float>(p, Mathf.Max(0.01f, w)));
            }
            foreach (ConfigNode r in n.GetNodes("RESIDENT")) { var g = HiveGroup.Parse(r); if (g != null) h.residents.Add(g); }
            foreach (ConfigNode r in n.GetNodes("WAVE")) { var g = HiveGroup.Parse(r); if (g != null) h.waves.Add(g); }
            return h;
        }

        public string PickModel(float u)
        {
            float tot = 0f; foreach (var m in models) tot += m.Value;
            float r = u * tot;
            foreach (var m in models) { if (r < m.Value) return m.Key; r -= m.Value; }
            return models.Count > 0 ? models[models.Count - 1].Key : null;
        }
    }

    public class HiveGroup
    {
        public string lifeform; public int min = 1, max = 1, every = 1; public float leash = 120f, chance = 1f;
        public LifeformDef Def { get { LifeformDef d; return lifeform != null && XenoDatabase.Lifeforms.TryGetValue(lifeform, out d) ? d : null; } }
        public static HiveGroup Parse(ConfigNode n)
        {
            var g = new HiveGroup { lifeform = n.GetValue("lifeform") };
            if (string.IsNullOrEmpty(g.lifeform)) return null;
            string c = n.GetValue("count");
            if (!string.IsNullOrEmpty(c))
            {
                var p = c.Split(','); int a;
                if (p.Length > 0 && int.TryParse(p[0].Trim(), out a)) g.min = g.max = Math.Max(0, a);
                if (p.Length > 1 && int.TryParse(p[1].Trim(), out a)) g.max = Math.Max(g.min, a);
            }
            n.TryGetValue("leash", ref g.leash); n.TryGetValue("chance", ref g.chance); n.TryGetValue("every", ref g.every);
            g.every = Math.Max(1, g.every);
            return g;
        }
    }

    /// <summary>Anything weapons and rams can hurt: creatures (CreatureHealth) and hives (HiveSite).</summary>
    public interface IXenoDamageable
    {
        bool Dead { get; }
        Vector3 Centre { get; }
        float Radius { get; }
        float ArmorMM { get; }
        void TakeDamage(float dmg, Vector3 point, Vessel source, bool kinetic, string what);
    }

    /// <summary>One hive standing in the world.</summary>
    public class HiveSite : MonoBehaviour, IXenoDamageable
    {
        public HiveDef def; public CelestialBody body; public string id;
        public double lat, lon;
        public float hp;
        public bool Dead { get; private set; }
        public float Radius { get; private set; }
        public float ArmorMM { get { return def.armorMM; } }
        public Vector3 Centre { get { return transform.position + transform.up * height * 0.35f; } }

        float height, scale, tick, nextWave, alarmUntil, collapseT = -1f;
        bool residentsSpawned, announced;
        int wavesSent;
        float rearmAt = -1f;
        readonly List<CreatureController> mine = new List<CreatureController>();   // residents we spawned
        Vessel target;
        readonly List<Vector3> exitsLocal = new List<Vector3>();
        readonly Dictionary<uint, float> lastRam = new Dictionary<uint, float>();
        Renderer[] rends;
        Color[] baseColors;

        public static HiveSite Build(HiveDef d, CelestialBody b, double la, double lo, float heading, float scale, string modelPath, string id, bool dead)
        {
            GameObject prefab = string.IsNullOrEmpty(modelPath) ? null : GameDatabase.Instance.GetModelPrefab(modelPath);
            if (prefab == null) { XenoLog.Warn("Hive " + d.name + ": model '" + modelPath + "' not found"); return null; }
            GameObject go = Instantiate(prefab);
            go.name = "XenoHive_" + d.name; go.SetActive(true);
            var h = go.AddComponent<HiveSite>();
            h.def = d; h.body = b; h.lat = la; h.lon = lo; h.id = id; h.scale = scale;
            h.hp = XenoScenario.Instance != null ? XenoScenario.Instance.HiveHp(id, d.hp) : d.hp;   // partial damage persists
            foreach (Rigidbody rb in go.GetComponentsInChildren<Rigidbody>(true)) Destroy(rb);
            foreach (Collider c in go.GetComponentsInChildren<Collider>(true))
            {
                c.gameObject.layer = XenoCombat.HitboxLayer; c.enabled = true;
                var mc = c as MeshCollider; if (mc != null) mc.convex = false;
                var tag = c.gameObject.GetComponent<CreatureHitbox>() ?? c.gameObject.AddComponent<CreatureHitbox>();
                tag.target = h;
            }
            foreach (Transform t in go.GetComponentsInChildren<Transform>(true))
                if (t.name.StartsWith("spawn_")) h.exitsLocal.Add(go.transform.InverseTransformPoint(t.position));
            go.transform.localScale = Vector3.one * scale;
            Vector3 up, north, east;
            Geo.Frame(b, la, lo, out up, out north, out east);
            Vector3 fwd = north * Mathf.Cos(heading * Mathf.Deg2Rad) + east * Mathf.Sin(heading * Mathf.Deg2Rad);
            // footprint from the meshes (model space, y up), then sit on the LOWEST ground under it: on a slope the
            // downhill side would otherwise float
            float foot = 5f;
            foreach (MeshFilter mf in go.GetComponentsInChildren<MeshFilter>(true))
                if (mf.sharedMesh != null)
                {
                    Bounds mb = mf.sharedMesh.bounds;
                    foot = Mathf.Max(foot, new Vector2(mb.center.x, mb.center.z).magnitude + Mathf.Max(mb.extents.x, mb.extents.z));
                }
            foot *= scale * 0.7f;
            double ground = Geo.Terrain(b, la, lo);
            for (int k = 0; k < 8; k++)
            {
                double sla = la, slo = lo, ang = k * Math.PI / 4;
                Geo.Offset(b, ref sla, ref slo, Math.Cos(ang) * foot, Math.Sin(ang) * foot);
                ground = Math.Min(ground, Geo.Terrain(b, sla, slo));
            }
            double alt = ground - d.sink * scale;
            go.transform.position = b.GetWorldSurfacePosition(la, lo, alt);
            go.transform.rotation = Quaternion.LookRotation(fwd, up);
            go.transform.SetParent(b.pqsController != null ? b.pqsController.transform : b.transform, true);   // glued: floating origin handled
            // a kinematic body on the root so rams raise OnCollisionEnter here
            var rbody = go.AddComponent<Rigidbody>(); rbody.isKinematic = true; rbody.useGravity = false; rbody.collisionDetectionMode = CollisionDetectionMode.Discrete;
            h.rends = go.GetComponentsInChildren<Renderer>(true);
            Bounds bb = new Bounds(go.transform.position, Vector3.zero);
            foreach (var r in h.rends) bb.Encapsulate(r.bounds);
            h.height = Mathf.Max(5f, Vector3.Dot(bb.extents, up) * 2f);
            h.Radius = Mathf.Max(5f, bb.extents.magnitude * 0.55f);
            if (dead) h.SetCollapsed(1f);
            else XenoCombat.Targets.Add(h);
            return h;
        }

        void OnDestroy() { XenoCombat.Targets.Remove(this); }

        bool Dormant { get { return Dead || (!string.IsNullOrEmpty(def.dormantIf) && XenoScenario.IsExtinct(def.dormantIf)); } }

        Vector3d ExitWorld(int i)
        {
            if (exitsLocal.Count == 0) return transform.position + transform.forward * Radius;
            return transform.TransformPoint(exitsLocal[i % exitsLocal.Count]);
        }

        void SpawnAt(HiveGroup g, int count, Vessel provoke, int exit)
        {
            var sp = XenoSpawner.Instance; var d = g.Def;
            if (sp == null || d == null || count <= 0 || XenoScenario.IsExtinct(d.name)) return;
            Vector3d w = ExitWorld(exit);
            double la = body.GetLatitude(w), lo = body.GetLongitude(w);
            var made = sp.SpawnGroup(d, body, la, lo, count);
            if (provoke == null) mine.AddRange(made);
            foreach (var c in made)
            {
                c.homeLat = lat; c.homeLon = lon; c.homeRadius = provoke != null ? g.leash * 4f : g.leash;
                if (provoke != null) c.Provoke(provoke, d.aggro != null ? d.aggro.aggroTime : 45f);
            }
        }

        void Update()
        {
            if (collapseT >= 0f && collapseT < 1f) { collapseT = Mathf.Min(1f, collapseT + Time.deltaTime / 5f); SetCollapsed(collapseT); }
            var av = FlightGlobals.ActiveVessel;
            if (av == null || Dormant || body == null || av.mainBody != body) return;
            tick -= Time.deltaTime;
            if (tick > 0f) return;
            tick = 0.5f;
            Vector3d me = transform.position;
            double dAct = (av.GetWorldPos3D() - me).magnitude;
            // residents: when the active vessel comes near; again after it has been away long enough for them to despawn
            if (residentsSpawned && dAct > def.residentRange * 1.5 && mine.TrueForAll(c => c == null)) { residentsSpawned = false; mine.Clear(); }
            if (!residentsSpawned && dAct < def.residentRange)
            {
                residentsSpawned = true;
                var rnd = new System.Random((int)XenoHash.Hash(id));
                int k = 0;
                foreach (var g in def.residents)
                    if (rnd.NextDouble() <= g.chance) SpawnAt(g, rnd.Next(g.min, g.max + 1), null, k++);
            }
            // alarm: something landed (or a kerbal on foot) within alarmRadius
            Vessel best = null; double bd = def.alarmRadius + Radius;
            foreach (Vessel v in FlightGlobals.VesselsLoaded)
            {
                if (v == null || v.mainBody != body || v.vesselType == VesselType.Debris || v.vesselType == VesselType.Flag || v.vesselType == VesselType.SpaceObject) continue;
                if (!v.LandedOrSplashed) continue;
                double d = (v.GetWorldPos3D() - me).magnitude;
                if (d < bd) { bd = d; best = v; }
            }
            if (best != null) { target = best; alarmUntil = Time.time + 30f; }
            if (target == null || Time.time > alarmUntil)
            {
                target = null;
                // the hive refills its waves a while after the alarm ends (it used to stay spent until reload)
                if (wavesSent > 0)
                {
                    if (rearmAt < 0f) rearmAt = Time.time + def.rearmTime;
                    else if (Time.time > rearmAt) { wavesSent = 0; rearmAt = -1f; announced = false; }
                }
                return;
            }
            rearmAt = -1f;
            if (!announced && !string.IsNullOrEmpty(def.alarmMessage) && target == av)
            {
                announced = true;
                ScreenMessages.PostScreenMessage("<color=#FF7060>" + def.alarmMessage + "</color>", 6f, ScreenMessageStyle.UPPER_CENTER);
            }
            if (wavesSent < def.maxWaves && Time.time >= nextWave)
            {
                wavesSent++; nextWave = Time.time + def.waveInterval;
                var rnd = new System.Random((int)XenoHash.Hash(id) + wavesSent * 977);
                int k = rnd.Next(0, 8);
                foreach (var g in def.waves)
                    if (wavesSent % g.every == 0 && rnd.NextDouble() <= g.chance) SpawnAt(g, rnd.Next(g.min, g.max + 1), target, k++);
            }
        }

        public void TakeDamage(float dmg, Vector3 point, Vessel source, bool kinetic, string what)
        {
            if (Dead || dmg <= 0f) return;
            dmg *= 1f - def.armor * (kinetic ? 1f : 0.5f);
            hp -= dmg;
            if (XenoScenario.Instance != null) XenoScenario.Instance.SetHiveHp(id, hp);
            if (IsNear(1500f)) XenoFx.Burst(point, new Color(0.45f, 0.35f, 0.24f, 0.8f), Mathf.Clamp((int)(dmg / 200f), 6, 50), 2f, 9f, 0.15f, 0.6f, 1f);
            XenoLog.Dbg(string.Format("Hive {0} hit by {1} for {2:F0} ({3:F0}/{4:F0})", id, what, dmg, Mathf.Max(0, hp), def.hp));
            // a wounded hive always sounds the alarm at whoever hurt it
            if (source != null) { target = source; alarmUntil = Time.time + 45f; }
            if (hp <= 0f) Die(source);
        }

        bool IsNear(float m)
        {
            var v = FlightGlobals.ActiveVessel;
            return v != null && (v.GetWorldPos3D() - (Vector3d)transform.position).magnitude < m;
        }

        void Die(Vessel killer)
        {
            Dead = true;
            XenoCombat.Targets.Remove(this);
            collapseT = 0f;
            XenoFx.Burst(Centre, new Color(0.5f, 0.4f, 0.28f, 0.7f), 400, 4f, 18f, 1.5f, 5f, 0.3f);
            if (XenoScenario.Instance != null) XenoScenario.Instance.HiveDestroyed(this, killer);
            ScreenMessages.PostScreenMessage(string.Format("<color=#E0C090>The {0} collapses.</color>", def.displayName), 5f, ScreenMessageStyle.UPPER_CENTER);
        }

        /// <summary>0 standing .. 1 a slumped, darkened husk (sunk by a third of its height, tilted, blackened).</summary>
        void SetCollapsed(float k)
        {
            if (collapseT < 0f) { collapseT = k; Dead = true; }
            float e = k * k * (3f - 2f * k);
            if (rends != null)
            {
                if (baseColors == null)
                {
                    baseColors = new Color[rends.Length];
                    for (int i = 0; i < rends.Length; i++)
                        baseColors[i] = rends[i] != null && rends[i].sharedMaterial != null && rends[i].sharedMaterial.HasProperty("_Color") ? rends[i].sharedMaterial.color : Color.white;
                }
                for (int i = 0; i < rends.Length; i++)       // darken from each material's own colour (the inner galleries are already dark)
                    if (rends[i] != null && rends[i].material != null && rends[i].material.HasProperty("_Color"))
                        rends[i].material.color = Color.Lerp(baseColors[i], baseColors[i] * new Color(0.4f, 0.37f, 0.35f, 1f), e);
            }
            transform.localScale = new Vector3(scale * (1f + 0.08f * e), scale * (1f - 0.35f * e), scale * (1f + 0.08f * e));
        }

        void OnCollisionEnter(Collision c)
        {
            if (Dead || c.collider == null) return;
            Part p = c.collider.GetComponentInParent<Part>();
            if (p == null || p.vessel == null) return;
            float v = c.relativeVelocity.magnitude;
            if (v < 5f) return;
            float last;
            if (lastRam.TryGetValue(p.flightID, out last) && Time.time - last < 0.5f) return;
            lastRam[p.flightID] = Time.time;
            float kj = 0.5f * (float)p.vessel.totalMass * 1000f * v * v / 1000f;
            TakeDamage(kj * XenoCombat.RamDamageScale, c.contacts.Length > 0 ? c.contacts[0].point : Centre, p.vessel, true, "impact");
        }
    }

    /// <summary>Places and culls hives around the active vessel (called from the spawner's tick, like FeatureField).</summary>
    public static class HiveField
    {
        public static readonly Dictionary<string, HiveDef> Defs = new Dictionary<string, HiveDef>();
        public static readonly Dictionary<string, HiveSite> Active = new Dictionary<string, HiveSite>();
        static readonly HashSet<string> empty = new HashSet<string>();     // sites whose biome turned out wrong (never retried)

        public static void LoadDefs()
        {
            Defs.Clear();
            foreach (UrlDir.UrlConfig url in GameDatabase.Instance.GetConfigs("XENO_HIVE"))
            {
                HiveDef h = HiveDef.Parse(url.config);
                if (h == null) { XenoDatabase.Problem("XENO_HIVE missing name/body in " + url.url); continue; }
                h.celestialBody = XenoDatabase.FindBody(h.body);
                if (h.celestialBody == null) { XenoLog.Info("Hive " + h.name + " skipped: body '" + h.body + "' not installed"); continue; }
                h.biomes = XenoDatabase.SplitList(url.config.GetValue("biomes")).Select(XenoDatabase.NormBiome).ToArray();
                if (h.models.Count == 0) XenoDatabase.Problem("XENO_HIVE " + h.name + " has no MODEL");
                foreach (var g in h.residents.Concat(h.waves))
                    if (!XenoDatabase.Lifeforms.ContainsKey(g.lifeform)) XenoDatabase.Problem("XENO_HIVE " + h.name + ": unknown lifeform '" + g.lifeform + "'");
                Defs[h.name] = h;
            }
            if (Defs.Count > 0) XenoLog.Info("Hives: " + string.Join(", ", Defs.Keys.ToArray()));
        }

        public static void ClearAll()
        {
            foreach (var h in Active.Values) if (h != null) UnityEngine.Object.Destroy(h.gameObject);
            Active.Clear();
        }

        /// <summary>Keeps hives off cliffs and the flanks of the hive cathedrals: keeps the site if the ground under its
        /// footprint is flat enough, else tries 8 nearby spots (deterministic) and takes the flattest; false if none will do.</summary>
        /// <summary>Is (la, lo) within a lair's footprint (plus margin m)? Hives are never placed on top of a lair model.</summary>
        static bool NearLair(CelestialBody b, double la, double lo, float margin)
        {
            foreach (var ld in XenoDatabase.Lairs.Values)
            {
                if (ld.celestialBody != b || ld.forest != null) continue;
                var rec = LairManager.Site(ld);
                if (rec == null) continue;
                double n, e; Geo.Delta(b, la, lo, rec.lat, rec.lon, out n, out e);
                double r = ld.footprint * 1.25 + margin;
                if (n * n + e * e < r * r) return true;
            }
            return false;
        }

        static bool FlatSite(CelestialBody b, HiveDef d, float sc, ref double la, ref double lo, float seed)
        {
            double r = Math.Max(12.0, d.spacing * sc * 0.3);
            double limit = d.maxSlope * 2.0 * r;
            double best = HiveSlope.Relief(b, la, lo, r);
            if (best <= limit) return true;
            double bla = la, blo = lo;
            for (int k = 0; k < 8; k++)
            {
                double ang = (seed + k / 8.0) * Math.PI * 2, dist = r * (k < 4 ? 3.0 : 6.0);
                double sla = la, slo = lo; Geo.Offset(b, ref sla, ref slo, Math.Cos(ang) * dist, Math.Sin(ang) * dist);
                if (!d.InBiome(Geo.Biome(b, sla, slo))) continue;
                double rel = HiveSlope.Relief(b, sla, slo, r);
                if (rel < best) { best = rel; bla = sla; blo = slo; }
            }
            if (best > limit) return false;
            la = bla; lo = blo; return true;
        }

        public static void Update(Vessel v, CelestialBody body)
        {
            Vector3d obs = v.GetWorldPos3D();
            foreach (var key in Active.Keys.ToList())
            {
                var h = Active[key];
                if (h == null || h.body != body || (h.transform.position - (Vector3)obs).magnitude > h.def.viewDistance * 1.3f)
                { if (h != null) UnityEngine.Object.Destroy(h.gameObject); Active.Remove(key); }
            }
            double cell = XenoHash.CellSizeDeg(body);
            int vx = (int)Math.Floor(v.latitude / cell), vy = (int)Math.Floor(v.longitude / cell);
            foreach (var d in Defs.Values)
            {
                if (d.celestialBody != body) continue;
                int reach = Math.Max(1, (int)Math.Ceiling(d.viewDistance / (XenoSettings.TerritoryCellKm * 1000.0)));
                for (int cx = vx - reach; cx <= vx + reach; cx++)
                    for (int cy = vy - reach; cy <= vy + reach; cy++)
                    {
                        if (XenoHash.Cell(body.name, cx, cy, "hive:" + d.name) > Mathf.Clamp01(d.chance)) continue;
                        double fla = (cx + 0.15 + 0.7 * XenoHash.Cell(body.name, cx, cy, "hivex:" + d.name, 1)) * cell;
                        double flo = (cy + 0.15 + 0.7 * XenoHash.Cell(body.name, cx, cy, "hivey:" + d.name, 2)) * cell;
                        int n = d.minCount + (int)Math.Floor(XenoHash.Cell(body.name, cx, cy, "hiven:" + d.name, 3) * (d.maxCount - d.minCount + 0.999));
                        // every position of the field first (deterministic), so siblings can keep their distance
                        var fl = new double[n]; var fo = new double[n]; var skip = new bool[n];
                        for (int i = 0; i < n; i++)
                        {
                            fl[i] = fla; fo[i] = flo;
                            if (i > 0)
                            {
                                double a = XenoHash.Cell(body.name, cx, cy, "hivea:" + d.name + i, 4) * Math.PI * 2;
                                double r = d.fieldRadius * (0.3 + 0.7 * XenoHash.Cell(body.name, cx, cy, "hiver:" + d.name + i, 5));
                                Geo.Offset(body, ref fl[i], ref fo[i], Math.Cos(a) * r, Math.Sin(a) * r);
                            }
                            for (int j = 0; j < i && !skip[i]; j++)
                            {
                                if (skip[j]) continue;
                                double dn, de; Geo.Delta(body, fl[j], fo[j], fl[i], fo[i], out dn, out de);
                                if (dn * dn + de * de < d.spacing * d.scaleMax * d.spacing * d.scaleMax) skip[i] = true;
                            }
                        }
                        for (int i = 0; i < n; i++)
                        {
                            string id = body.name + ":" + d.name + ":" + cx + ":" + cy + ":" + i;
                            if (skip[i] || Active.ContainsKey(id) || empty.Contains(id)) continue;
                            double la = fl[i], lo = fo[i];
                            Vector3d pos = body.GetWorldSurfacePosition(la, lo, Geo.Terrain(body, la, lo));
                            if ((pos - obs).magnitude > d.viewDistance) continue;
                            if (!d.InBiome(Geo.Biome(body, la, lo)) || (body.ocean && Geo.Terrain(body, la, lo) < 1)) { empty.Add(id); continue; }
                            float u = XenoHash.Cell(body.name, cx, cy, "hivem:" + d.name + i, 6);
                            float sc = Mathf.Lerp(d.scaleMin, d.scaleMax, XenoHash.Cell(body.name, cx, cy, "hives:" + d.name + i, 7));
                            if (!FlatSite(body, d, sc, ref la, ref lo, XenoHash.Cell(body.name, cx, cy, "hivef:" + d.name + i, 9))) { empty.Add(id); continue; }
                            if (NearLair(body, la, lo, 40f * sc)) { empty.Add(id); continue; }      // keep clear of lair models (The Hive)
                            float hd = XenoHash.Cell(body.name, cx, cy, "hiveh:" + d.name + i, 8) * 360f;
                            bool dead = XenoScenario.Instance != null && XenoScenario.Instance.DestroyedHives.Contains(id);
                            var site = HiveSite.Build(d, body, la, lo, hd, sc, d.PickModel(u), id, dead);
                            if (site != null) Active[id] = site; else empty.Add(id);
                        }
                    }
            }
        }
    }

    public static class HiveSlope
    {
        /// <summary>Height range (m) of 9 terrain samples within r metres of (la, lo).</summary>
        public static double Relief(CelestialBody b, double la, double lo, double r)
        {
            double lo_ = Geo.Terrain(b, la, lo), hi = lo_;
            for (int k = 0; k < 8; k++)
            {
                double sla = la, slo = lo, ang = k * Math.PI / 4;
                Geo.Offset(b, ref sla, ref slo, Math.Cos(ang) * r, Math.Sin(ang) * r);
                double t = Geo.Terrain(b, sla, slo); if (t < lo_) lo_ = t; if (t > hi) hi = t;
            }
            return hi - lo_;
        }
    }

    public partial class XenoScenario
    {
        public readonly HashSet<string> DestroyedHives = new HashSet<string>();
        public readonly Dictionary<string, float> DamagedHives = new Dictionary<string, float>();     // id -> hp left

        public float HiveHp(string id, float full) { float h; return DamagedHives.TryGetValue(id, out h) ? Mathf.Min(h, full) : full; }
        public void SetHiveHp(string id, float hp) { if (hp > 0f) DamagedHives[id] = hp; else DamagedHives.Remove(id); }

        public void HiveDestroyed(HiveSite h, Vessel killer)
        {
            DestroyedHives.Add(h.id); DamagedHives.Remove(h.id);
            int n; Kills.TryGetValue("hive:" + h.def.name, out n); Kills["hive:" + h.def.name] = n + 1;
            if (h.def.destroyScience > 0f && ResearchAndDevelopment.Instance != null)
            {
                ResearchAndDevelopment.Instance.AddScience(h.def.destroyScience, TransactionReasons.ScienceTransmission);
                ScreenMessages.PostScreenMessage(string.Format("<color=#9FE07F>+{0:F0} science (hive destroyed)</color>", h.def.destroyScience), 4f, ScreenMessageStyle.UPPER_CENTER);
            }
            XenoLog.Info("Hive destroyed: " + h.id + " by " + (killer != null ? killer.vesselName : "unknown"));
        }
    }
}
