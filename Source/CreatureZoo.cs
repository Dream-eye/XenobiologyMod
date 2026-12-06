using System;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Zoo residents (ZooFacility.cs): life inside an enclosure. A resident is held inside its pen's footprint (and under
    /// an aviary or dome ceiling, and inside a tank's water), takes no notice of visitors outside the fence, and walks up
    /// to the glass when a curious species sees a kerbal. On top of ordinary behaviour the facility can direct:
    ///  - a feeding show: the predator runs down a feeder animal released into its pen, catches it, and eats;
    ///  - stalking: a predator pacing the fence nearest a prey enclosure;
    ///  - alarm: prey that spot a predator next door freeze, stare, and sometimes bolt for the far side.
    /// </summary>
    public partial class CreatureController
    {
        public ZooPen zooPen;                  // set by the facility: this creature lives in a zoo enclosure
        public string zooResidentId;           // the resident it represents (null for feeder animals)
        public bool zooFeeder;                 // released into a predator's pen for a feeding show

        CreatureController zooChase, zooFleeFrom;
        float zooChaseTimer, zooEatTimer, zooStalkTimer, zooAlarmTimer, zooGlassTimer, zooSwimTimer, zooThinkTimer;
        double zooStalkLat, zooStalkLon, zooAlarmBearing;
        double zooSwimY = double.NaN;
        public event Action<CreatureController> ZooAteFeeder;

        public bool ZooDead { get { return health != null && health.Dead; } }
        public bool ZooBusy { get { return zooChase != null || zooEatTimer > 0f || caughtBy != null; } }

        // ------------------------------------------------------------------ directions from the facility

        /// <summary>Feeding show: chase this animal round the pen and eat it.</summary>
        public void ZooChase(CreatureController prey, float timeout)
        {
            if (prey == null) return;
            zooChase = prey; zooChaseTimer = timeout; zooStalkTimer = 0f;
            prey.zooFleeFrom = this;
            if (state == CreatureState.Sleep) Enter(CreatureState.Alert);
        }

        /// <summary>Pace along the fence at the point nearest (lat, lon) for a while.</summary>
        public void ZooStalk(double la, double lo, float seconds)
        {
            if (ZooBusy || zooPen == null) return;
            zooPen.FencePointToward(this, la, lo, out zooStalkLat, out zooStalkLon);
            zooStalkTimer = seconds;
            zooAlarmBearing = Geo.Bearing(body, lat, lon, la, lo);
            if (state == CreatureState.Sleep) Enter(CreatureState.Alert);
        }

        /// <summary>Prey reaction to a predator next door: freeze and stare, maybe bolt away.</summary>
        public void ZooAlarm(double bearingToThreat, float seconds, bool bolt)
        {
            if (ZooBusy || state == CreatureState.Sleep && rng.NextDouble() < 0.7) return;
            zooAlarmBearing = bearingToThreat;
            zooAlarmTimer = seconds;
            if (bolt) { Enter(CreatureState.Flee); stateTimer = Rand(2f, 4f); targetHeading = bearingToThreat + 180.0 + Rand(-30f, 30f); }
            else { state = CreatureState.Alert; targetSpeed = 0f; }
        }

        // ------------------------------------------------------------------ thinking

        void ThinkZoo(float dt)
        {
            // eating a feeder
            if (zooEatTimer > 0f)
            {
                zooEatTimer -= dt; targetSpeed = 0f; state = CreatureState.Alert;
                if (zooEatTimer <= 0f) { stateTimer = Rand(6f, 12f); state = CreatureState.Idle; }
                return;
            }
            // the feeding show: run it down
            if (zooChase != null || zooChaseTimer > 0f)
            {
                if (ThinkZooChase(dt)) return;
            }
            // feeder animal: bolt from the predator, turning at the walls
            if (zooFleeFrom != null)
            {
                if (zooFleeFrom == null || zooFleeFrom.ZooDead) { zooFleeFrom = null; }
                else
                {
                    double d = (zooFleeFrom.WorldPos - WorldPos).magnitude;
                    double away = Geo.Bearing(body, zooFleeFrom.lat, zooFleeFrom.lon, lat, lon);
                    if (d < Math.Max(25.0, def.fleeDistance)) { state = CreatureState.Flee; targetSpeed = def.fleeSpeed; targetHeading = away + Math.Sin(Time.time * 0.7 + GetInstanceID()) * 35.0; }
                    else { state = CreatureState.Alert; targetSpeed = 0f; targetHeading = away + 180.0; }
                    return;
                }
            }
            // pacing the fence toward prey next door
            if (zooStalkTimer > 0f)
            {
                zooStalkTimer -= dt;
                if (WalkTo(zooStalkLat, zooStalkLon, def.speed * 0.55f, 1.5 + def.size * 0.3))
                {
                    // at the fence: sway back and forth along it, eyes on the prey
                    targetHeading = zooAlarmBearing + Math.Sin(Time.time * 0.5) * 70.0;
                    targetSpeed = def.speed * 0.3f;
                    state = CreatureState.Wander;
                    if (zooStalkTimer < 2f) { targetSpeed = 0f; state = CreatureState.Alert; targetHeading = zooAlarmBearing; }
                }
                return;
            }
            // alarmed prey
            if (zooAlarmTimer > 0f)
            {
                zooAlarmTimer -= dt;
                if (state == CreatureState.Flee && stateTimer > 0f) { stateTimer -= dt; targetSpeed = def.fleeSpeed; return; }
                state = CreatureState.Alert; targetSpeed = 0f; targetHeading = zooAlarmBearing;
                return;
            }
            // curious species come to the glass when a kerbal stands outside
            zooThinkTimer -= dt;
            if (zooThinkTimer <= 0f)
            {
                zooThinkTimer = Rand(3f, 7f);
                if (def.temperament == Temperament.Curious && !airborne && !def.sessile)
                {
                    Vessel k = NearestVisitor(35.0);
                    if (k != null && rng.NextDouble() < 0.6)
                    {
                        zooPen.FencePointToward(this, k.latitude, k.longitude, out zooStalkLat, out zooStalkLon);
                        zooGlassTimer = Rand(8f, 16f);
                        zooAlarmBearing = Geo.Bearing(body, lat, lon, k.latitude, k.longitude);
                    }
                }
            }
            if (zooGlassTimer > 0f)
            {
                zooGlassTimer -= dt;
                if (WalkTo(zooStalkLat, zooStalkLon, def.speed * 0.7f, 1.0 + def.size * 0.3)) { targetSpeed = 0f; state = CreatureState.Idle; targetHeading = zooAlarmBearing; }
                return;
            }
            Think(dt);    // ordinary life: grazing, wandering, sleeping, flying, swimming
        }

        bool ThinkZooChase(float dt)
        {
            var prey = zooChase;
            zooChaseTimer -= dt;
            if (prey == null || prey.ZooDead) { zooChase = null; zooChaseTimer = 0f; return false; }
            if (prey.caughtBy != null && prey.caughtBy != this) { zooChase = null; return false; }
            double d = (prey.WorldPos - WorldPos).magnitude;
            float reach = def.hunt != null && def.hunt.reach > 0f ? def.hunt.reach : Mathf.Max(1.4f, def.size * 0.4f + prey.def.size * 0.3f);
            targetHeading = Geo.Bearing(body, lat, lon, prey.lat, prey.lon);
            if (d > reach && zooChaseTimer > 0f)
            {
                // a short stalk, then the sprint
                bool sprint = d < Math.Max(18.0, def.size * 6.0) || zooChaseTimer < 40f;
                state = sprint ? CreatureState.Flee : CreatureState.Wander;      // Flee plays the run cycle
                targetSpeed = sprint ? def.fleeSpeed * 1.05f : def.speed * 0.5f;
                if (sprint && def.attack != null && attackCooldown <= 0f && d < reach * 2.2) StartAttack();   // the lunge
                return true;
            }
            // caught (or the clock ran out: the keepers make sure dinner arrives)
            float eat = def.hunt != null ? def.hunt.eatTime : 6f;
            prey.zooFleeFrom = null;
            prey.Caught(this, eat);
            zooEatTimer = eat; zooChase = null; zooChaseTimer = 0f;
            targetSpeed = 0f; state = CreatureState.Alert;
            if (def.attack != null && attackCooldown <= 0f) StartAttack();
            if (ZooAteFeeder != null) ZooAteFeeder(this);
            return true;
        }

        Vessel NearestVisitor(double range)
        {
            Vessel best = null; double bd = range;
            Vector3d me = WorldPos;
            foreach (Vessel v in FlightGlobals.VesselsLoaded)
            {
                if (v == null || !v.isEVA || v.mainBody != body) continue;
                double d = (v.GetWorldPos3D() - me).magnitude;
                if (d < bd) { bd = d; best = v; }
            }
            return best;
        }

        // ------------------------------------------------------------------ containment (after Move)

        void ZooConstrain(float dt)
        {
            var pen = zooPen;
            if (pen == null || pen.site == null) return;
            double x, y, z;
            pen.site.ToLocal(lat, lon, alt, out x, out y, out z);
            float margin = pen.Margin(def);
            double nx = x, nz = z;
            if (pen.ClampLocal(ref nx, ref nz, margin))
            {
                double la, lo;
                pen.site.FromLocal(nx, nz, out la, out lo);
                lat = la; lon = lo;
                if (zooFleeFrom == null) targetHeading = Geo.Bearing(body, lat, lon, pen.centerLat, pen.centerLon) + Rand(-40f, 40f);
                else targetHeading = heading + 110.0 + Rand(-30f, 30f);            // cornered prey jinks along the wall
                if (!airborne) speed *= 0.6f;
            }
            double dx = nx - pen.cx, dz = nz - pen.cz;

            double siteAlt = pen.site.alt, ly = alt - siteAlt;
            // ceilings: aviary nets, domes, cage roofs
            if (pen.hasCeiling)
            {
                double ceil = pen.CeilingAt(dx, dz) - Math.Max(0.3, def.size * 0.45);
                if (ly > ceil) { alt = siteAlt + ceil; if (vSpeed > 0f) vSpeed = 0f; if (airborne && glideTimer > 4f) glideTimer = 4f; }
            }
            // water volumes
            if (pen.water && ZooDefs.Aquatic(def))
            {
                double top = pen.waterTop - (def.habitat == Habitat.Water ? (def.waterline > 0 ? def.waterline : def.size * 0.15) : Math.Max(0.25, def.size * 0.4));
                double bottom = pen.waterBottom + Math.Max(0.2, def.size * 0.4);
                if (def.habitat == Habitat.Water) { alt = siteAlt + top; return; }
                if (top < bottom) top = bottom;
                if (pen.tank)
                {
                    // a land tank: we own the depth (the sea logic would put it below sea level)
                    zooSwimTimer -= dt;
                    if (double.IsNaN(zooSwimY) || zooSwimTimer <= 0f)
                    {
                        zooSwimTimer = Rand(4f, 11f);
                        zooSwimY = def.seafloor ? bottom : bottom + (top - bottom) * rng.NextDouble();
                    }
                    double cur = ly;
                    if (cur < bottom - 2 || cur > top + 2) cur = (top + bottom) * 0.5;
                    alt = siteAlt + MoveTowardsD(cur, zooSwimY, 0.5 * dt);
                }
                else if (ly > top) alt = siteAlt + top;
                else if (ly < bottom) alt = siteAlt + bottom;
            }
        }

        static double MoveTowardsD(double a, double b, double d) { return Math.Abs(b - a) <= d ? b : a + Math.Sign(b - a) * d; }
    }
}
