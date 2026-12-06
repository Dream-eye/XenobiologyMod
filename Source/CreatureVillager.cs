using System;
using System.Linq;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Townsfolk: speakers of a language (the Aveinai) living in a settlement. They are people, not animals:
    ///   * nobody attacks unless provoked (the vault wardens) - curiosity is not aggression;
    ///   * a visitor is greeted by one or two townsfolk (the elder and the astronomer always come), who walk
    ///     up, stop at a polite distance, look the kerbal over for a while and then go back to work;
    ///   * everyone else glances up when a stranger passes and carries on; merchants and wardens keep their posts;
    ///   * they keep personal space - from each other and from a kerbal that walks right up to them.
    /// </summary>
    public partial class CreatureController
    {
        float blockedTimer;            // > 0: walked into a wall or furniture a moment ago

        /// <summary>A wall (steep collider face) between here and the next step? Townsfolk use it so they stay indoors or out.</summary>
        bool WallAhead(double nl, double no, double step)
        {
            Vector3d here = WorldPos;
            Vector3 up = Geo.Up(body, here);
            Vector3d there = body.GetWorldSurfacePosition(nl, no, alt);
            Vector3 dir = (Vector3)(there - here); dir = Vector3.ProjectOnPlane(dir, up);
            if (dir.sqrMagnitude < 1e-8f) return false;
            dir.Normalize();
            RaycastHit hit;
            foreach (float h in new[] { 0.5f, 1.3f })
                if (Geo.RaycastScenery((Vector3)here + up * h, dir, out hit, (float)Math.Abs(step) + 0.45f)
                    && Vector3.Dot(hit.normal, up) < 0.6f) return true;
            return false;
        }

        /// <summary>Put a townsperson on the floor it is standing over (a spawn under a roof must not land on the roof).</summary>
        public void SettleIndoors()
        {
            double t = XenoForest.Floor(body, lat, lon, Geo.Terrain(body, lat, lon));
            Vector3 n; double g = Geo.GroundAltitude(body, lat, lon, t, out n, HeadroomM);
            if (n != Vector3.zero) { groundAlt = g; alt = g; groundNormal = n; }
        }

        Vessel greetTarget;
        float greetTimer, greetCooldown, glanceTimer, glanceCooldown, personalTimer;
        int villagerKind = -1;          // 0 = not a villager, 1 = villager

        /// <summary>A speaker of some language living in (or spawned by) a settlement.</summary>
        public bool IsVillager
        {
            get
            {
                if (homeLair == null && lair == null) return false;
                if (villagerKind < 0) villagerKind = XenoLanguages.All.Values.Any(d => d.SpokenBy(def)) ? 1 : 0;
                return villagerKind == 1;
            }
        }

        bool Stationed { get { return Is("merchant") || Is("warden"); } }
        public string VariantName { get { return variant; } }
        /// <summary>Awake, at work and not walking home: someone you can trade with or talk to.</summary>
        public bool AtWork { get { return state != CreatureState.Sleep && !leaving; } }
        public double GroundGap { get { return alt - Geo.Terrain(body, lat, lon); } }
        bool EagerGreeter { get { return lair != null || Is("astronomer"); } }   // the elder (the town's resident) and the astronomer
        bool Is(string v) { return string.Equals(variant, v, StringComparison.OrdinalIgnoreCase); }

        static int Greeters(Vessel v, CreatureController except)
        {
            var sp = XenoSpawner.Instance; if (sp == null || v == null) return 0;
            int n = 0;
            foreach (var c in sp.Creatures) if (c != null && c != except && c.greetTarget == v && !c.EagerGreeter) n++;
            return n;
        }

        bool leaving; double leaveLat, leaveLon; float leaveDelay, leaveTimer;

        /// <summary>Go home for the night: after a short delay walk to (la, lo) and vanish there.</summary>
        public void LeaveTown(double la, double lo, float delay)
        {
            leaving = true; leaveLat = la; leaveLon = lo; leaveDelay = delay; leaveTimer = 0f; greetTarget = null;
        }

        void Vanish()
        {
            var sp = XenoSpawner.Instance;
            if (sp != null) sp.Creatures.Remove(this);
            Destroy(gameObject);
        }

        /// <summary>Full AI for flock villagers (called from Think).</summary>
        void ThinkVillager(float dt, bool threat, double tDist, double tBearing)
        {
            if (leaving)
            {
                if (leaveDelay > 0f) { leaveDelay -= dt; }
                else
                {
                    leaveTimer += dt;
                    if (state == CreatureState.Sleep) Enter(CreatureState.Idle);
                    double d = DistTo(leaveLat, leaveLon);
                    if (d < 3.0 || leaveTimer > 180f) { Vanish(); return; }
                    state = CreatureState.Wander; targetHeading = Geo.Bearing(body, lat, lon, leaveLat, leaveLon); targetSpeed = def.speed;
                    homeRadius = 0f;                                                 // the leash no longer pulls them back
                    return;
                }
            }
            if (state == CreatureState.Sleep)
            {
                targetSpeed = 0f;
                if ((stateTimer <= 0f || stateTimer > 5000f) && !IsSleepTime()) { Enter(CreatureState.Idle); stateTimer = Rand(2f, 5f); }
                return;
            }
            if (VillagerReact(dt, threat, tDist, tBearing)) return;
            VillagerDay(dt);
        }

        /// <summary>React to visitors. Returns true when it set this frame's state.</summary>
        bool VillagerReact(float dt, bool threat, double tDist, double tBearing)
        {
            greetCooldown -= dt; glanceCooldown -= dt; if (blockedTimer > 0f) blockedTimer -= dt;
            Vessel v = threat ? threatVessel : null;
            bool visitor = v != null && (v.isEVA || v.Landed || v.Splashed) && tDist < Math.Max(def.alertDistance, 30f) * 1.5;

            // ---- personal space: a kerbal walking right up makes them step back (never shove, never strike)
            if (visitor && tDist < 1.8 && greetTarget != v && !Stationed)        // stall-keepers and guards hold their ground
            {
                personalTimer = 0.8f;
            }
            if (personalTimer > 0f && v != null)
            {
                personalTimer -= dt;
                state = CreatureState.Wander;
                targetHeading = tBearing + 180.0;
                targetSpeed = def.speed * 0.7f;
                return true;
            }

            // ---- greeting a visitor
            if (greetTarget != null)
            {
                bool gone = greetTarget != v || !visitor || greetTarget.mainBody != body;
                if (gone || greetTimer <= 0f) { EndGreeting(); return false; }
                double stop = EagerGreeter ? 3.2 : 4.5 + (XenoHash.Hash(name) % 3u) * 0.7;
                bool leashed = homeRadius > 0 && DistTo(homeLat, homeLon) > homeRadius + 30f;
                targetHeading = tBearing;
                if (tDist > stop && !leashed && blockedTimer <= 0f)
                {
                    state = CreatureState.Approach;
                    targetSpeed = tDist > 15 ? def.speed : def.speed * 0.6f;
                    SteerApart(0.9f);
                }
                else
                {
                    state = CreatureState.Alert;              // stands, looks the stranger over (crown raised, idle anim)
                    targetSpeed = 0f;
                    greetTimer -= dt;
                }
                return true;
            }

            if (visitor)
            {
                // ---- become a greeter? (the elder and the astronomer always; otherwise at most two townsfolk)
                bool may = !Stationed && greetCooldown <= 0f && tDist < def.alertDistance
                           && (EagerGreeter || (Greeters(v, this) < 2 && rng.NextDouble() < dt * 0.12));
                if (may)
                {
                    greetTarget = v;
                    greetTimer = EagerGreeter ? Rand(25f, 45f) : Rand(10f, 22f);
                    return true;
                }
                // ---- glance at the stranger, then back to work
                float glanceRange = Is("merchant") ? 12f : Is("warden") ? 18f : 14f;
                if (tDist < glanceRange && glanceCooldown <= 0f && glanceTimer <= 0f)
                {
                    glanceTimer = Stationed ? Rand(4f, 8f) : Rand(1.5f, 3.5f);
                    glanceCooldown = Stationed ? Rand(6f, 12f) : Rand(25f, 50f);
                }
            }
            if (glanceTimer > 0f)
            {
                glanceTimer -= dt;
                if (v != null) { state = CreatureState.Alert; targetHeading = tBearing; targetSpeed = 0f; return true; }
            }
            return false;
        }

        void EndGreeting()
        {
            greetTarget = null;
            greetCooldown = EagerGreeter ? Rand(60f, 120f) : Rand(120f, 300f);
            Enter(CreatureState.Wander); stateTimer = Rand(4f, 8f);
            if (homeRadius > 0) targetHeading = Geo.Bearing(body, lat, lon, homeLat, homeLon) + Rand(-20f, 20f);
        }

        /// <summary>An ordinary working day: potter about the work place, rest, keep apart from neighbours.</summary>
        void VillagerDay(float dt)
        {
            if (state == CreatureState.Alert || state == CreatureState.Approach || state == CreatureState.Flee || state == CreatureState.Follow)
            { state = CreatureState.Idle; stateTimer = Rand(1f, 3f); }
            if (stateTimer <= 0f)
            {
                if (def.sleep != null && IsSleepTime()) { Enter(CreatureState.Sleep); stateTimer = 9999f; return; }
                // stall-keepers and guards mostly stand at their post; others work (idle plays the work clips) and stroll
                bool rest = rng.NextDouble() < (Stationed ? 0.8 : 0.5);
                state = rest ? CreatureState.Idle : CreatureState.Wander;
                stateTimer = rest ? Rand(6f, 18f) : Rand(3f, 8f);
                if (homeRadius > 0)
                {
                    double la = homeLat, lo = homeLon;
                    float r = homeRadius * 0.8f * Mathf.Sqrt((float)rng.NextDouble()), a = Rand(0f, Mathf.PI * 2f);
                    Geo.Offset(body, ref la, ref lo, Math.Cos(a) * r, Math.Sin(a) * r);
                    targetHeading = Geo.Bearing(body, lat, lon, la, lo);
                }
                else targetHeading = heading + Rand(-70f, 70f);
            }
            if (TooFarFromHome()) { state = CreatureState.Wander; targetHeading = Geo.Bearing(body, lat, lon, homeLat, homeLon); }
            if (Stationed && homeRadius > 0 && state == CreatureState.Idle && DistTo(homeLat, homeLon) > 1.2)
            {   // back to the post: a merchant belongs behind the counter, a warden at the door
                state = CreatureState.Wander; targetHeading = Geo.Bearing(body, lat, lon, homeLat, homeLon); stateTimer = 1.5f;
            }
            targetSpeed = state == CreatureState.Idle ? 0f : def.speed * 0.6f;
            if (!SteerApart(state == CreatureState.Idle ? 0.75f : 0.9f) && state == CreatureState.Idle) targetSpeed = 0f;
        }

        /// <summary>
        /// Keep a little space from other villagers. Returns true when it had to move this creature
        /// (an idle villager standing inside someone else sidesteps).
        /// </summary>
        bool SteerApart(float minGap)
        {
            var sp = XenoSpawner.Instance; if (sp == null) return false;
            double pn = 0, pe = 0;
            foreach (var c in sp.Creatures)
            {
                if (c == null || c == this || c.body != body || c.def.sessile) continue;
                double n, e; Geo.Delta(body, c.lat, c.lon, lat, lon, out n, out e);   // from them to me
                double d2 = n * n + e * e;
                if (d2 > minGap * minGap * 4 || d2 < 1e-6) continue;
                double w = 1.0 / d2; pn += n * w; pe += e * w;
            }
            if (pn * pn + pe * pe < 1e-4) return false;
            double away = Math.Atan2(pe, pn) * Geo.Rad2Deg;
            if (state == CreatureState.Idle)
            {
                state = CreatureState.Wander; targetHeading = away; targetSpeed = def.speed * 0.5f;
                stateTimer = Mathf.Min(stateTimer, 1.2f);
                return true;
            }
            // moving: bend the path away from the neighbour
            float k = Mathf.Clamp01((float)Math.Sqrt(pn * pn + pe * pe) * minGap * 0.5f);
            targetHeading = targetHeading + Mathf.DeltaAngle((float)targetHeading, (float)away) * 0.5f * k;
            return true;
        }
    }
}
