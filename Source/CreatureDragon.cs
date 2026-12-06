using System;
using System.Collections.Generic;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// DRAGON { } on a lair's resident: a large, fast flier that breathes fire. It keeps its own flight model and routine:
    /// by day it perches on the crag above its cave (the model's "perch" transform) and flies wide patrol circles over its
    /// territory; at dusk it lands at the cave mouth, walks in and sleeps on its hoard (the "den"); at dawn it walks out
    /// and takes off. Anything that enters its territory is hunted: grounded targets get strafing fire passes, aircraft are
    /// chased down (it is fast, but not jet fast) and burned from behind; kerbals who walk into the cave meet it on the
    /// ground. It gives up when the target leaves its leash, and is woken by thieves (LairDef HOARD).
    ///   cruiseSpeed = 45, maxSpeed = 125, attackSpeed = 70   m/s
    ///   accel = 16            m/s^2 (decelerates 1.5x faster)
    ///   turnRate = 42         deg/s at 50 m/s (slower above, faster below)
    ///   climbRate = 24, diveRate = 50                         m/s
    ///   patrolRadius = 1800, patrolHeight = 260               circles round the lair this far out and this high above it
    ///   territory = 3500      vessels within this of the cave mouth (and lower than maxTargetHeight above the ground) are attacked
    ///   leash = 7000          never chases further than this from the cave mouth
    ///   maxTargetHeight = 3500, disengageTime = 25
    ///   perchTime = 40, 140   seconds on the perch between patrols;  patrolTime = 70, 170
    ///   takeoffTime = 2.6, landTime = 2.4, walkSpeed = 4
    ///   breathRange = 75, breathAngle = 18 (cone half-angle), breathTime = 3.2, breathCooldown = 6
    ///   breathDps = 160       to parts (through BDArmory hitpoints when installed, else Xenobiology's part wear)
    ///   kerbalDps = 70, creatureDps = 400, heat = 500 (K/s added to the skin of parts in the cone)
    ///   flameSpeed = 55       m/s of the flame front (visual)
    ///   groundFireTime = 8, groundFireRadius = 7, groundFireDps = 35    the burning ground where the flame lands
    ///   muzzle = mouth, head = head                            model transforms (flame origin; head direction)
    ///   breathAnim = breath, airBreathAnim = airbreath, flapAnim = flap, glideAnim = glide, diveAnim = dive
    ///   wakeDistance = 45, wakeChance = 0.25                  intruders this close to the den rouse it (per second chance)
    ///   massifHeight = 0, massifRadius = 220, massifFront = 100   the lair model's own mountain, which the PQS terrain doesn't
    ///                         know about: metres above the lair origin, its radius, and how far the cliff face is in front
    ///                         of the origin (toward the entrance). Flight avoids it except on final approach.
    ///   spotMessage, wakeMessage, roarMessage                 screen messages
    /// </summary>
    public class DragonInfo
    {
        public float cruiseSpeed = 45f, maxSpeed = 125f, attackSpeed = 70f, accel = 16f, turnRate = 42f, climbRate = 24f, diveRate = 50f;
        public float patrolRadius = 1800f, patrolHeight = 260f, territory = 3500f, leash = 7000f, maxTargetHeight = 3500f, disengageTime = 25f;
        public float perchMin = 40f, perchMax = 140f, patrolMin = 70f, patrolMax = 170f;
        public float takeoffTime = 2.6f, landTime = 2.4f, walkSpeed = 4f;
        public float breathRange = 75f, breathAngle = 18f, breathTime = 3.2f, breathCooldown = 6f;
        public float breathDps = 160f, kerbalDps = 70f, creatureDps = 400f, heat = 500f, flameSpeed = 55f;
        public float groundFireTime = 8f, groundFireRadius = 7f, groundFireDps = 35f;
        public string muzzle = "mouth", head = "head";
        public string breathAnim = "breath", airBreathAnim = "airbreath", flapAnim = "flap", glideAnim = "glide", diveAnim = "dive";
        public float wakeDistance = 45f, wakeChance = 0.25f;
        public float massifHeight = 0f, massifRadius = 220f, massifFront = 100f;   // the lair's own mountain (the PQS doesn't know it is there)
        public string spotMessage = "", wakeMessage = "", roarMessage = "";

        public static DragonInfo Parse(ConfigNode n)
        {
            if (n == null) return null;
            var d = new DragonInfo();
            n.TryGetValue("cruiseSpeed", ref d.cruiseSpeed); n.TryGetValue("maxSpeed", ref d.maxSpeed); n.TryGetValue("attackSpeed", ref d.attackSpeed);
            n.TryGetValue("accel", ref d.accel); n.TryGetValue("turnRate", ref d.turnRate); n.TryGetValue("climbRate", ref d.climbRate); n.TryGetValue("diveRate", ref d.diveRate);
            n.TryGetValue("patrolRadius", ref d.patrolRadius); n.TryGetValue("patrolHeight", ref d.patrolHeight); n.TryGetValue("territory", ref d.territory);
            n.TryGetValue("leash", ref d.leash); n.TryGetValue("maxTargetHeight", ref d.maxTargetHeight); n.TryGetValue("disengageTime", ref d.disengageTime);
            Pair(n, "perchTime", ref d.perchMin, ref d.perchMax); Pair(n, "patrolTime", ref d.patrolMin, ref d.patrolMax);
            n.TryGetValue("takeoffTime", ref d.takeoffTime); n.TryGetValue("landTime", ref d.landTime); n.TryGetValue("walkSpeed", ref d.walkSpeed);
            n.TryGetValue("breathRange", ref d.breathRange); n.TryGetValue("breathAngle", ref d.breathAngle); n.TryGetValue("breathTime", ref d.breathTime);
            n.TryGetValue("breathCooldown", ref d.breathCooldown); n.TryGetValue("breathDps", ref d.breathDps); n.TryGetValue("kerbalDps", ref d.kerbalDps);
            n.TryGetValue("creatureDps", ref d.creatureDps); n.TryGetValue("heat", ref d.heat); n.TryGetValue("flameSpeed", ref d.flameSpeed);
            n.TryGetValue("groundFireTime", ref d.groundFireTime); n.TryGetValue("groundFireRadius", ref d.groundFireRadius); n.TryGetValue("groundFireDps", ref d.groundFireDps);
            d.muzzle = n.GetValue("muzzle") ?? d.muzzle; d.head = n.GetValue("head") ?? d.head;
            d.breathAnim = n.GetValue("breathAnim") ?? d.breathAnim; d.airBreathAnim = n.GetValue("airBreathAnim") ?? d.airBreathAnim;
            d.flapAnim = n.GetValue("flapAnim") ?? d.flapAnim; d.glideAnim = n.GetValue("glideAnim") ?? d.glideAnim; d.diveAnim = n.GetValue("diveAnim") ?? d.diveAnim;
            n.TryGetValue("wakeDistance", ref d.wakeDistance); n.TryGetValue("wakeChance", ref d.wakeChance);
            n.TryGetValue("massifHeight", ref d.massifHeight); n.TryGetValue("massifRadius", ref d.massifRadius); n.TryGetValue("massifFront", ref d.massifFront);
            d.spotMessage = n.GetValue("spotMessage") ?? ""; d.wakeMessage = n.GetValue("wakeMessage") ?? ""; d.roarMessage = n.GetValue("roarMessage") ?? "";
            d.maxSpeed = Mathf.Max(d.maxSpeed, d.cruiseSpeed); d.breathAngle = Mathf.Clamp(d.breathAngle, 3f, 60f);
            return d;
        }

        static void Pair(ConfigNode n, string key, ref float a, ref float b)
        {
            string s = n.GetValue(key); if (string.IsNullOrEmpty(s)) return;
            string[] p = s.Split(','); float x;
            if (p.Length > 0 && float.TryParse(p[0].Trim(), out x)) a = b = x;
            if (p.Length > 1 && float.TryParse(p[1].Trim(), out x)) b = Mathf.Max(a, x);
        }
    }

    /// <summary>
    /// HOARD { } on a XENO_LAIR: treasure an EVA kerbal can carry off from beside the model's hoard_## transforms
    /// ("Take from the Hoard" in the field kit). Every grab may wake the keeper; while it is awake it notices at once.
    ///   gold = 400, silver = 1500         coins in the hoard (what is taken is remembered in the save)
    ///   grabGold = 6, 14                  coins per grab
    ///   grabSilver = 15, 40
    ///   range = 9                         metres from a hoard_## marker
    ///   wakeChance = 0.5                  chance one grab wakes a sleeping keeper (the second always does)
    ///   goldPart / silverPart             coin goods (default: the body's coins by value)
    ///   message = ...                     shown on the first grab
    /// </summary>
    public class HoardInfo
    {
        public int gold = 400, silver = 1500, grabGold0 = 6, grabGold1 = 14, grabSilver0 = 15, grabSilver1 = 40;
        public float range = 9f, wakeChance = 0.5f;
        public string goldPart, silverPart, message = "";
        public static HoardInfo Parse(ConfigNode n)
        {
            if (n == null) return null;
            var h = new HoardInfo();
            n.TryGetValue("gold", ref h.gold); n.TryGetValue("silver", ref h.silver);
            IPair(n, "grabGold", ref h.grabGold0, ref h.grabGold1); IPair(n, "grabSilver", ref h.grabSilver0, ref h.grabSilver1);
            n.TryGetValue("range", ref h.range); n.TryGetValue("wakeChance", ref h.wakeChance);
            h.goldPart = n.GetValue("goldPart"); h.silverPart = n.GetValue("silverPart"); h.message = n.GetValue("message") ?? "";
            return h;
        }
        static void IPair(ConfigNode n, string key, ref int a, ref int b)
        {
            string s = n.GetValue(key); if (string.IsNullOrEmpty(s)) return;
            string[] p = s.Split(','); int x;
            if (p.Length > 0 && int.TryParse(p[0].Trim(), out x)) a = b = x;
            if (p.Length > 1 && int.TryParse(p[1].Trim(), out x)) b = Math.Max(a, x);
        }
    }

    public partial class CreatureController
    {
        /// <summary>Clip the rig plays instead of the state's own (looping states only). Set by behaviours like the dragon's.</summary>
        public string AnimOverride;

        enum DMode { Start, Sleep, Waking, WalkOut, Takeoff, Patrol, ReturnPerch, LandPerch, Perched, FlyHome, LandMouth, WalkIn, Hunt, GroundFight }
        DMode dmode = DMode.Start;
        float dTimer, dBreathCd, dBreathT, dLoseTimer, dTick, dTerrTimer, dRoarCd, dStir;
        float dragonBank = 30f;
        double dPerchLat, dPerchLon, dPerchAlt, dLairAlt, dFloorAhead;
        bool dPerchKnown, dSpotted, dWokeOnce;
        double dLandFromLat, dLandFromLon, dLandFromAlt, dLandLat, dLandLon, dLandAlt;
        double dPatrolAng;
        int dPatrolDir = 1;
        Vessel dTarget;
        DragonBreath breath;
        double dWantAlt;

        DragonInfo D { get { return def.dragon; } }

        // ------------------------------------------------------------------ public hooks

        /// <summary>Thieves, attackers: the dragon comes for them (and wakes up, roaring).</summary>
        public void DragonProvoke(Vessel v, bool fromHoard)
        {
            if (v == null || def.dragon == null) return;
            dTarget = v; dLoseTimer = 0f; provoker = v; provokedTimer = 600f;
            if (dmode == DMode.Sleep)
            {
                if (fromHoard && !dWokeOnce && rng.NextDouble() > (lair != null && lair.def.hoard != null ? lair.def.hoard.wakeChance : 0.5f))
                {   // a light sleeper: it stirs, and the next grab will wake it
                    dWokeOnce = true;
                    if (v == FlightGlobals.ActiveVessel) ScreenMessages.PostScreenMessage("<color=#FFB060>The dragon stirs in its sleep... a great eye opens, then closes.</color>", 5f, ScreenMessageStyle.UPPER_CENTER);
                    provoker = null; provokedTimer = 0f; dTarget = null;
                    return;
                }
                Wake(true);
            }
        }

        void DragonHurt(Vessel source) { if (source != null) DragonProvoke(source, false); }

        // ------------------------------------------------------------------ geometry helpers

        void FindPerch()
        {
            if (dPerchKnown || lair == null) return;
            Transform t = lair.FindChild("perch");
            dLairAlt = lair.alt;
            if (t != null) { dPerchLat = body.GetLatitude(t.position); dPerchLon = body.GetLongitude(t.position); dPerchAlt = body.GetAltitude(t.position); }
            else { dPerchLat = lair.penLat; dPerchLon = lair.penLon; dPerchAlt = Geo.Terrain(body, dPerchLat, dPerchLon); }
            dPerchKnown = true;
        }

        /// <summary>Lowest safe altitude ahead: terrain (sampled a few times a second) and the lair's own mountain.</summary>
        double FloorAhead(float dt)
        {
            dTerrTimer -= dt;
            if (dTerrTimer <= 0f)
            {
                dTerrTimer = Lod <= 1 ? 0.25f : 0.6f;
                double best = double.MinValue;
                bool finalApproach = (dmode == DMode.ReturnPerch || dmode == DMode.FlyHome) && dApproachStage == 1;
                foreach (float s in new[] { 2.5f, 6f })
                {
                    double la = lat, lo = lon;
                    double d = Math.Max(40.0, speed * s);
                    Geo.Offset(body, ref la, ref lo, Math.Cos(heading * Geo.Deg2Rad) * d, Math.Sin(heading * Geo.Deg2Rad) * d);
                    double t = Geo.Terrain(body, la, lo); if (body.ocean) t = Math.Max(t, 0.0);
                    if (!finalApproach) t = Math.Max(t, MassifTop(la, lo));
                    best = Math.Max(best, t);
                }
                dFloorAhead = Math.Max(best, finalApproach ? double.MinValue : MassifTop(lat, lon));
            }
            return dFloorAhead;
        }

        /// <summary>Top of the lair's own mountain at a point (or -inf off it): high behind the cliff face, lower on its brow.</summary>
        double MassifTop(double la, double lo)
        {
            if (lair == null || D.massifHeight <= 0f) return double.MinValue;
            double x, z; lair.Local(la, lo, out x, out z);
            if (Math.Abs(x) > D.massifRadius || z < -D.massifRadius || z > D.massifFront + 10.0) return double.MinValue;
            return dLairAlt + (z > D.massifFront - 45.0 ? D.massifHeight * 0.5 : D.massifHeight);
        }

        bool TargetValid(Vessel v)
        {
            return v != null && v.loaded && v.mainBody == body && v.state != Vessel.State.DEAD && v.parts != null && v.parts.Count > 0;
        }

        Vessel ScanTerritory()
        {
            if (lair == null) return null;
            Vessel best = null; double bd = D.territory;
            foreach (Vessel v in FlightGlobals.VesselsLoaded)
            {
                if (v == null || v.mainBody != body || v.vesselType == VesselType.Debris || v.vesselType == VesselType.Flag || v.vesselType == VesselType.SpaceObject) continue;
                if (MountController.IsRiding(v)) continue;
                if (v.heightFromTerrain > D.maxTargetHeight) continue;
                double d = lair.DistFromEntrance(v.latitude, v.longitude);
                if (d < bd) { bd = d; best = v; }
            }
            return best;
        }

        // ------------------------------------------------------------------ AI

        void ThinkDragon(float dt)
        {
            FindPerch();
            if (breath == null) { breath = gameObject.AddComponent<DragonBreath>(); breath.Init(this, D); }
            if (dBreathCd > 0f) dBreathCd -= dt;
            if (dRoarCd > 0f) dRoarCd -= dt;
            actionTimer += dt;
            dTimer -= dt;
            bool night = def.sleep != null ? IsSleepTime() : !Geo.IsDaylight(body, lat, lon);
            if (dmode == DMode.Start) StartRoutine(night);

            // breathing in progress
            if (dBreathT > 0f)
            {
                dBreathT -= dt;
                if (dBreathT <= 0f) { breath.End(); dBreathCd = D.breathCooldown; }
                else breath.Aim(dTarget);
            }

            // sense intruders (awake)
            dTick -= dt;
            if (dTick <= 0f && dmode != DMode.Sleep && dTarget == null)
            {
                dTick = 0.5f;
                if (dmode != DMode.Hunt && dmode != DMode.GroundFight && dmode != DMode.Takeoff && dmode != DMode.LandPerch && dmode != DMode.LandMouth)
                {
                    Vessel v = ScanTerritory();
                    if (v != null) BeginHunt(v);
                }
            }

            switch (dmode)
            {
                case DMode.Sleep: ThinkSleep(dt, night); break;
                case DMode.Waking:
                    targetSpeed = 0f; speed = 0f;
                    if (StateProgress >= 1f) { Enter(CreatureState.Alert); dmode = dTarget != null && lair.Inside(dTarget.latitude, dTarget.longitude) ? DMode.GroundFight : DMode.WalkOut; }
                    break;
                case DMode.WalkOut:
                    if (WalkToward(lair.entranceLat, lair.entranceLon, D.walkSpeed * (dTarget != null ? 2.2f : 1f), 8.0))
                    {
                        targetHeading = BearingTo(lair.entranceLat, lair.entranceLon) + 180.0;   // facing out
                        Takeoff(DMode.Patrol);
                    }
                    if (dTarget != null && TargetValid(dTarget) && lair.Inside(dTarget.latitude, dTarget.longitude)) dmode = DMode.GroundFight;
                    break;
                case DMode.Takeoff: UpdateTakeoff(dt); break;
                case DMode.Patrol: ThinkPatrol(dt, night); break;
                case DMode.ReturnPerch: ThinkApproach(dt, dPerchLat, dPerchLon, dPerchAlt, DMode.LandPerch); break;
                case DMode.FlyHome: ThinkApproach(dt, lair.entranceLat, lair.entranceLon, Geo.Terrain(body, lair.entranceLat, lair.entranceLon), DMode.LandMouth); break;
                case DMode.LandPerch:
                case DMode.LandMouth: UpdateLanding(dt); break;
                case DMode.Perched:
                    targetSpeed = 0f; speed = 0f;
                    if (dTarget != null) { if (state != CreatureState.Roar || StateProgress >= 1f) Takeoff(DMode.Hunt); break; }
                    if (state != CreatureState.Roar) { state = dTimer < 6f && rng.NextDouble() < 0.02 ? CreatureState.Alert : CreatureState.Idle; }
                    if (state == CreatureState.Roar && StateProgress >= 1f) Enter(CreatureState.Idle);
                    if (rng.NextDouble() < dt * 0.05) targetHeading = heading + Rand(-60f, 60f);
                    if (night || dTimer <= 0f) { targetHeading = heading; Takeoff(night ? DMode.FlyHome : DMode.Patrol); }
                    break;
                case DMode.WalkIn:
                    if (WalkToward(lair.denLat, lair.denLon, D.walkSpeed, 6.0))
                    {
                        targetHeading = BearingTo(lair.entranceLat, lair.entranceLon);
                        if (Mathf.Abs(Mathf.DeltaAngle((float)heading, (float)targetHeading)) < 20f) { dmode = DMode.Sleep; Enter(CreatureState.Sleep); dWokeOnce = false; }
                        else state = CreatureState.Idle;
                    }
                    if (!night && dTarget == null) dmode = DMode.WalkOut;
                    break;
                case DMode.Hunt: ThinkHunt(dt, night); break;
                case DMode.GroundFight: ThinkGroundFight(dt, night); break;
            }

            // animation choice on the wing
            AnimOverride = null;
            if (dBreathT > 0f) AnimOverride = airborne ? D.airBreathAnim : D.breathAnim;
            else if (airborne && state == CreatureState.Glide)
            {
                if (vSpeed < -18f && speed > D.cruiseSpeed * 1.3f) AnimOverride = D.diveAnim;
                else if (vSpeed > 2.5f || speed < targetSpeed - 4f || speed < 30f) AnimOverride = D.flapAnim;
                else AnimOverride = D.glideAnim;
            }
        }

        void StartRoutine(bool night)
        {
            if (night)
            {   // spawned in the den (LairInstance does that at night): asleep on the hoard
                lat = lair.denLat; lon = lair.denLon; ResetGround(Geo.GroundAltitude(body, lat, lon, Geo.Terrain(body, lat, lon) + 15, out groundNormal, 30));
                heading = BearingTo(lair.entranceLat, lair.entranceLon);
                airborne = false; dmode = DMode.Sleep; Enter(CreatureState.Sleep);
                return;
            }
            if (rng.NextDouble() < 0.5) { DragonSnapToPerch(); return; }
            // already on the wing, somewhere on its circuit
            dPatrolAng = rng.NextDouble() * 360.0;
            double la = lair.entranceLat, lo = lair.entranceLon;
            Geo.Offset(body, ref la, ref lo, Math.Cos(dPatrolAng * Geo.Deg2Rad) * D.patrolRadius, Math.Sin(dPatrolAng * Geo.Deg2Rad) * D.patrolRadius);
            lat = la; lon = lo; airborne = true; speed = D.cruiseSpeed; vSpeed = 0f;
            alt = Math.Max(Geo.Terrain(body, la, lo), dLairAlt) + D.patrolHeight;
            heading = (dPatrolAng + 90.0 * dPatrolDir + 360.0) % 360.0;
            dmode = DMode.Patrol; Enter(CreatureState.Glide); dTimer = Rand(D.patrolMin, D.patrolMax);
        }

        void DragonSnapToPerch()
        {
            lat = dPerchLat; lon = dPerchLon; alt = dPerchAlt; groundAlt = dPerchAlt;
            airborne = false; speed = 0f; vSpeed = 0f;
            heading = lair.heading;                      // looking out over the valley
            dmode = DMode.Perched; Enter(CreatureState.Idle); dTimer = Rand(D.perchMin, D.perchMax);
        }

        void RoarMessage()
        {
            if (FlightGlobals.ActiveVessel != null && IsNear(6000f))
                ScreenMessages.PostScreenMessage("<color=#FF9050>" + (string.IsNullOrEmpty(D.roarMessage) ? "A roar rolls down from the mountain." : D.roarMessage) + "</color>", 4f, ScreenMessageStyle.UPPER_CENTER);
        }

        void Wake(bool angry)
        {
            dmode = DMode.Waking; Enter(CreatureState.Roar, 3.5f); dRoarCd = 25f;
            ScareWildlife(800f);
            if (angry && FlightGlobals.ActiveVessel != null && IsNear(3000f))
                ScreenMessages.PostScreenMessage("<color=#FF6040>" + (string.IsNullOrEmpty(D.wakeMessage) ? "The dragon wakes - and it knows what you have taken." : D.wakeMessage) + "</color>", 6f, ScreenMessageStyle.UPPER_CENTER);
        }

        void ThinkSleep(float dt, bool night)
        {
            targetSpeed = 0f; speed = 0f; state = CreatureState.Sleep;
            // something close to the den may rouse it
            double tDist, tBearing;
            if (NearestThreat(out tDist, out tBearing) && tDist < D.wakeDistance && rng.NextDouble() < D.wakeChance * dt)
            {
                dTarget = threatVessel; Wake(true); return;
            }
            if (!night) { dmode = DMode.WalkOut; Enter(CreatureState.Wander); }
        }

        bool WalkToward(double la, double lo, float spd, double arrive)
        {
            airborne = false;
            double d = DistTo(la, lo);
            if (d <= arrive) { targetSpeed = 0f; return true; }
            targetHeading = BearingTo(la, lo);
            targetSpeed = d < arrive * 3 ? spd * 0.6f : spd;
            if (state != CreatureState.Wander && state != CreatureState.Flee) Enter(spd > D.walkSpeed * 1.5f ? CreatureState.Flee : CreatureState.Wander);
            return false;
        }

        void Takeoff(DMode then)
        {
            dmode = DMode.Takeoff; dNext = then;
            Enter(CreatureState.Takeoff, D.takeoffTime);
        }
        DMode dNext;

        void UpdateTakeoff(float dt)
        {
            float p = StateProgress;
            if (p > 0.32f && !airborne) { airborne = true; vSpeed = D.climbRate * 0.6f; speed = Mathf.Max(speed, 10f); }
            targetSpeed = airborne ? D.cruiseSpeed * 0.6f : 0f;
            dWantAlt = alt + 60.0;
            if (p >= 1f)
            {
                Enter(CreatureState.Glide);
                dmode = dTarget != null ? DMode.Hunt : dNext;
                if (dmode == DMode.Patrol) { dTimer = Rand(D.patrolMin, D.patrolMax); dPatrolAng = BearingFrom(lair.entranceLat, lair.entranceLon); }
            }
        }

        double BearingFrom(double la, double lo) { return Geo.Bearing(body, la, lo, lat, lon); }

        void ThinkPatrol(float dt, bool night)
        {
            state = CreatureState.Glide;
            // circle the lair; every so often swing wide or tighten
            double r = DistTo(lair.entranceLat, lair.entranceLon);
            double ang = BearingFrom(lair.entranceLat, lair.entranceLon);
            double want = D.patrolRadius * (1.0 + 0.25 * Math.Sin(Time.time * 0.013 + lat));
            double tangent = ang + 90.0 * dPatrolDir;
            double correction = Mathf.Clamp((float)((r - want) / want) * 120f, -70f, 70f) * dPatrolDir;
            targetHeading = tangent + correction;
            targetSpeed = D.cruiseSpeed * (0.9f + 0.2f * Mathf.PerlinNoise(Time.time * 0.02f, 1.3f));
            dWantAlt = Math.Max(dLairAlt, Geo.Terrain(body, lat, lon)) + D.patrolHeight * (0.85 + 0.3 * Mathf.PerlinNoise(Time.time * 0.01f, 7.7f));
            if (rng.NextDouble() < dt * 0.004) dPatrolDir = -dPatrolDir;
            if (night || dTimer <= 0f) { dmode = night ? DMode.FlyHome : DMode.ReturnPerch; dApproachStage = 0; }
        }

        int dApproachStage;

        /// <summary>Fly out to a point in front of the landing spot (down the valley), turn in, slow, and land.</summary>
        void ThinkApproach(float dt, double la, double lo, double landAlt, DMode landMode)
        {
            state = CreatureState.Glide;
            double h = lair.heading * Geo.Deg2Rad;
            double fla = la, flo = lo;
            Geo.Offset(body, ref fla, ref flo, Math.Cos(h) * 650.0, Math.Sin(h) * 650.0);    // final-approach fix, out in front
            if (dApproachStage == 0)
            {
                targetHeading = BearingTo(fla, flo); targetSpeed = D.cruiseSpeed;
                dWantAlt = Math.Max(landAlt + 90.0, Geo.Terrain(body, lat, lon) + 80.0);
                if (DistTo(fla, flo) < 140.0) dApproachStage = 1;
                return;
            }
            double d = DistTo(la, lo);
            targetHeading = BearingTo(la, lo);
            targetSpeed = Mathf.Lerp(16f, D.cruiseSpeed * 0.8f, Mathf.Clamp01((float)(d / 650.0)));
            dWantAlt = landAlt + 6.0 + Math.Min(90.0, d * 0.14);
            if (Mathf.Abs(Mathf.DeltaAngle((float)heading, (float)targetHeading)) > 70f && d < 250.0) { dApproachStage = 0; return; }   // overshot: go round
            if (d < 45.0 + speed * 0.6 && Math.Abs(alt - landAlt) < 45.0)
            {
                dmode = landMode;
                dLandFromLat = lat; dLandFromLon = lon; dLandFromAlt = alt; dLandLat = la; dLandLon = lo; dLandAlt = landAlt;
                Enter(CreatureState.Landing, D.landTime);
            }
        }

        void UpdateLanding(float dt)
        {
            float p = StateProgress;
            float e = Mathf.SmoothStep(0f, 1f, p);
            lat = dLandFromLat + (dLandLat - dLandFromLat) * e;
            lon = dLandFromLon + (dLandLon - dLandFromLon) * e;
            alt = dLandFromAlt + (dLandAlt - dLandFromAlt) * Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(p * 1.3f));
            speed = Mathf.Lerp(speed, 0f, dt * 2f); vSpeed = 0f;
            if (p >= 1f)
            {
                airborne = false; speed = 0f; groundAlt = dLandAlt; alt = dLandAlt;
                if (dmode == DMode.LandPerch) { dmode = DMode.Perched; heading = lair.heading; Enter(CreatureState.Idle); dTimer = Rand(D.perchMin, D.perchMax); }
                else if (dTarget != null && TargetValid(dTarget)) { dmode = DMode.GroundFight; Enter(CreatureState.Alert); }
                else { dmode = DMode.WalkIn; Enter(CreatureState.Wander); }
            }
        }

        void BeginHunt(Vessel v)
        {
            if (v == null) return;
            dTarget = v; dLoseTimer = 0f;
            if (!dSpotted && v == FlightGlobals.ActiveVessel)
            {
                dSpotted = true;
                ScreenMessages.PostScreenMessage("<color=#FF7040>" + (string.IsNullOrEmpty(D.spotMessage) ? "A vast shadow wheels overhead. The dragon has seen you." : D.spotMessage) + "</color>", 6f, ScreenMessageStyle.UPPER_CENTER);
            }
            switch (dmode)
            {
                case DMode.Perched:
                    if (dRoarCd <= 0f) { Enter(CreatureState.Roar, 3.2f); dRoarCd = 30f; ScareWildlife(800f); RoarMessage(); }
                    else Takeoff(DMode.Hunt);
                    break;
                case DMode.Patrol: case DMode.ReturnPerch: case DMode.FlyHome: dmode = DMode.Hunt; break;
                case DMode.WalkIn: case DMode.WalkOut:
                    dmode = lair.Inside(v.latitude, v.longitude) || DistTo(v.latitude, v.longitude) < 150 ? DMode.GroundFight : DMode.WalkOut; break;
            }
        }

        void EndHunt(bool night)
        {
            dTarget = null; provoker = null; provokedTimer = 0f;
            if (airborne) { dmode = night ? DMode.FlyHome : DMode.ReturnPerch; dApproachStage = 0; Enter(CreatureState.Glide); }
            else dmode = night ? DMode.WalkIn : DMode.WalkOut;
        }

        bool LoseCheck(float dt, bool night)
        {
            bool gone = !TargetValid(dTarget);
            if (!gone)
            {
                bool far = lair.DistFromEntrance(dTarget.latitude, dTarget.longitude) > D.leash || dTarget.heightFromTerrain > D.maxTargetHeight * 1.3;
                dLoseTimer = far ? dLoseTimer + dt : Mathf.Max(0f, dLoseTimer - dt);
                gone = dLoseTimer > D.disengageTime;
            }
            if (gone) EndHunt(night);
            return gone;
        }

        void ThinkHunt(float dt, bool night)
        {
            if (LoseCheck(dt, night)) return;
            Vessel v = dTarget;
            if (!airborne) { if (DistTo(v.latitude, v.longitude) < 150 || lair.Inside(v.latitude, v.longitude)) { dmode = DMode.GroundFight; return; } Takeoff(DMode.Hunt); return; }
            state = CreatureState.Glide;
            // the thief ran into the cave: land at the mouth and go in after it
            if ((lair.Inside(v.latitude, v.longitude) || lair.DistFromEntrance(v.latitude, v.longitude) < 110) && (v.isEVA || v.LandedOrSplashed))
            {
                dmode = DMode.FlyHome; dApproachStage = DistTo(lair.entranceLat, lair.entranceLon) < 900 ? 1 : 0;
                return;
            }
            Vector3d me = WorldPos, tp = v.CoM;
            Vector3d rel = tp - me; double dist = rel.magnitude;
            bool grounded = v.isEVA || v.LandedOrSplashed || (v.heightFromTerrain < 60 && v.srfSpeed < 40);
            double tvla = v.latitude, tvlo = v.longitude;
            if (!grounded)
            {   // pursuit with lead
                double lead = Math.Min(4.0, dist / Math.Max(30.0, D.maxSpeed));
                Vector3d fut = tp + (Vector3d)v.srf_velocity * lead;
                tvla = body.GetLatitude(fut); tvlo = body.GetLongitude(fut);
                targetHeading = BearingTo(tvla, tvlo);
                targetSpeed = D.maxSpeed;
                dWantAlt = body.GetAltitude(fut);
            }
            else
            {   // strafing passes: line up, come in low and hot, burn, overfly, climb out and come round again
                double hd = DistTo(tvla, tvlo);
                targetHeading = BearingTo(tvla, tvlo);
                float off = Mathf.Abs(Mathf.DeltaAngle((float)heading, (float)targetHeading));
                bool inbound = off < 50f;
                targetSpeed = inbound ? D.attackSpeed : D.cruiseSpeed * 1.1f;
                double tAlt = v.altitude;
                dWantAlt = inbound ? tAlt + Mathf.Lerp(28f, 110f, Mathf.Clamp01((float)((hd - 120.0) / 600.0))) : tAlt + 130.0;
                if (!inbound && hd < 350) targetHeading = heading + 25f * dPatrolDir;      // keep running out before turning back
            }
            TryBreath(v, dist);
        }

        void TryBreath(Vessel v, double dist)
        {
            if (dBreathT > 0f || dBreathCd > 0f || breath == null) return;
            if (dist > D.breathRange * 1.25 + XenoCombat.VesselRadius(v)) return;
            Vector3 dir = ((Vector3)(v.CoM - breath.MuzzlePos)).normalized;
            if (Vector3.Angle(breath.HeadForward, dir) > 45f) return;
            dBreathT = D.breathTime; breath.Begin(v);
            if (dRoarCd <= 0f && audio != null) { audio.OnState(CreatureState.Roar); dRoarCd = 8f; }
        }

        void ThinkGroundFight(float dt, bool night)
        {
            if (LoseCheck(dt, night)) return;
            Vessel v = dTarget;
            double d = DistTo(v.latitude, v.longitude);
            bool inside = lair.Inside(v.latitude, v.longitude);
            if (!inside && d > 220 && !lair.Inside(lat, lon)) { targetHeading = BearingTo(v.latitude, v.longitude); Takeoff(DMode.Hunt); return; }
            if (!inside && lair.Inside(lat, lon) && d > 60)
            {   // it ran out of the cave: after it, then up
                WalkToward(lair.entranceLat, lair.entranceLon, D.walkSpeed * 2.5f, 10.0);
                if (DistTo(lair.entranceLat, lair.entranceLon) < 14) Takeoff(DMode.Hunt);
                TryBreath(v, (v.CoM - WorldPos).magnitude);
                return;
            }
            targetHeading = BearingTo(v.latitude, v.longitude);
            float off = Mathf.Abs(Mathf.DeltaAngle((float)heading, (float)targetHeading));
            if (d > D.breathRange * 0.7) { targetSpeed = D.walkSpeed * 2.5f; if (state != CreatureState.Flee) Enter(CreatureState.Flee); }
            else
            {
                targetSpeed = 0f;
                if (dBreathT <= 0f && state != CreatureState.Alert && state != CreatureState.Roar) Enter(CreatureState.Alert);
                if (state == CreatureState.Roar && StateProgress >= 1f) Enter(CreatureState.Alert);
                if (off < 25f) TryBreath(v, (v.CoM - WorldPos).magnitude);
            }
        }

        // ------------------------------------------------------------------ motion

        void MoveDragon(float dt)
        {
            if (attackCooldown > 0) attackCooldown -= dt;
            if (dmode == DMode.LandPerch || dmode == DMode.LandMouth) return;          // UpdateLanding places it
            if (dmode == DMode.Perched || dmode == DMode.Sleep || dmode == DMode.Waking)
            {
                if (dmode == DMode.Perched) { lat = dPerchLat; lon = dPerchLon; alt = dPerchAlt; }
                heading = (heading + Mathf.Clamp(Mathf.DeltaAngle((float)heading, (float)targetHeading), -25f * dt, 25f * dt) + 360.0) % 360.0;
                return;
            }
            if (!airborne)
            {
                speed = Mathf.MoveTowards(speed, targetSpeed, (targetSpeed > speed ? 3f : 6f) * dt);
                float tr = state == CreatureState.Flee ? 60f : 40f;
                heading = (heading + Mathf.Clamp(Mathf.DeltaAngle((float)heading, (float)targetHeading), -tr * dt, tr * dt) + 360.0) % 360.0;
                if (Mathf.Abs(speed) > 0.01f)
                {
                    double step = speed * dt, nl = lat, no = lon;
                    Geo.Offset(body, ref nl, ref no, Math.Cos(heading * Geo.Deg2Rad) * step, Math.Sin(heading * Geo.Deg2Rad) * step);
                    Vector3 nrm; bool fresh;
                    double terr = ProbeTerrain(nl, no, false, out nrm, out fresh);
                    lat = nl; lon = no; groundAlt = terr; if (fresh && nrm != Vector3.zero) groundNormal = nrm;
                }
                probeTimer -= dt;
                if (dmode == DMode.Takeoff && StateProgress < 0.32f) { alt = groundAlt; return; }
                alt = groundAlt;
                return;
            }
            // ---- on the wing
            float acc = targetSpeed > speed ? D.accel : D.accel * 1.5f;
            if (vSpeed < -10f) acc += -vSpeed * 0.3f;                                  // diving builds speed
            speed = Mathf.MoveTowards(speed, Mathf.Clamp(targetSpeed, 12f, D.maxSpeed), acc * dt);
            float rate = D.turnRate * Mathf.Clamp(50f / Mathf.Max(20f, speed), 0.45f, 1.6f);
            float dh = Mathf.DeltaAngle((float)heading, (float)targetHeading);
            heading = (heading + Mathf.Clamp(dh, -rate * dt, rate * dt) + 360.0) % 360.0;
            dragonBank = 50f;
            double floor = FloorAhead(dt);
            double want = Math.Max(dWantAlt, floor + 35.0);
            if (dmode == DMode.Takeoff) want = Math.Max(want, alt + 40.0);
            float wantV = Mathf.Clamp((float)(want - alt) * 0.45f, -D.diveRate, D.climbRate);
            if (alt < floor + 25.0) wantV = Mathf.Max(wantV, D.climbRate);              // terrain ahead: pull up hard
            vSpeed = Mathf.MoveTowards(vSpeed, wantV, 14f * dt);
            if (vSpeed > 3f) speed = Mathf.Max(12f, speed - vSpeed * 0.08f * dt);       // climbing costs a little speed
            double stepH = speed * dt;
            double la2 = lat, lo2 = lon;
            Geo.Offset(body, ref la2, ref lo2, Math.Cos(heading * Geo.Deg2Rad) * stepH, Math.Sin(heading * Geo.Deg2Rad) * stepH);
            lat = la2; lon = lo2;
            alt += vSpeed * dt;
            double hard = Geo.Terrain(body, lat, lon) + 6.0;
            if (dmode != DMode.Takeoff && alt < hard) { alt = hard; if (vSpeed < 0) vSpeed = 0; }
            groundAlt = Math.Min(groundAlt, alt);
        }
    }

    /// <summary>
    /// The dragon's fire: a fake-volumetric flame. Three crossed, additive sheets along the jet carry a scrolling
    /// turbulence texture (the flame's coherent core); additive billows expand and redden along it, dark smoke rolls off
    /// the end, embers fly, and two flickering lights burn at the muzzle and the flame front. Everything is simulated in
    /// the creature's frame, so the jet stays attached however fast it flies. Damage is a cone test every 0.1 s against
    /// parts, kerbals and creatures; where the cone meets the ground it leaves burning patches (DragonGroundFire).
    /// </summary>
    public class DragonBreath : MonoBehaviour
    {
        CreatureController owner; DragonInfo info;
        Transform muzzle, head;
        GameObject rootGo; Transform emitter;
        ParticleSystem core, smoke, embers;
        Light lightA, lightB;
        readonly List<Transform> sheets = new List<Transform>(); readonly List<Material> sheetMats = new List<Material>();
        bool active; float t, tick, fireTick;
        Vector3 aim = Vector3.forward;
        Vessel target;
        static Material fireMat, smokeMat, emberMat;
        static Texture2D flameTex;

        public Vector3 MuzzlePos { get { return muzzle != null ? muzzle.position : owner.transform.position + owner.transform.forward * owner.def.size * 0.45f + owner.transform.up * owner.def.size * 0.3f; } }
        public Vector3 HeadForward
        {
            get
            {
                if (muzzle != null && head != null) { Vector3 d = muzzle.position - head.position; if (d.sqrMagnitude > 1e-4f) return d.normalized; }
                return owner.transform.forward;
            }
        }

        public void Init(CreatureController c, DragonInfo d)
        {
            owner = c; info = d;
            muzzle = c.FindChildRecursive(d.muzzle); head = c.FindChildRecursive(d.head);
            rootGo = new GameObject("xeno_dragonfire");
            rootGo.transform.SetParent(c.transform, false);
            emitter = rootGo.transform;
            Mats();
            float life = d.breathRange / Mathf.Max(10f, d.flameSpeed);
            float scale = d.breathRange / 75f;
            // core billows: hot white-yellow at the muzzle, orange, then deep red as they swell and slow
            var cg = new GameObject("core"); cg.transform.SetParent(emitter, false);
            core = MakePS(cg, fireMat, life * 0.75f, life * 1.05f, d.flameSpeed * 0.9f, d.flameSpeed * 1.1f, 1.2f * scale, 2.2f * scale, 0f, 220f);
            Shape(core, d.breathAngle * 0.55f, 0.6f);
            Grow(core, 1f, 6.5f);
            Fade(core, new[] { new GradientColorKey(new Color(1f, 0.97f, 0.8f), 0f), new GradientColorKey(new Color(1f, 0.62f, 0.15f), 0.25f), new GradientColorKey(new Color(0.9f, 0.25f, 0.05f), 0.6f), new GradientColorKey(new Color(0.35f, 0.06f, 0.02f), 1f) },
                 new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.9f, 0.06f), new GradientAlphaKey(0.75f, 0.5f), new GradientAlphaKey(0f, 1f) });
            Churn(core, 2.5f * scale);
            // smoke: slower, longer lived, rolling up off the flame
            var sg = new GameObject("smoke"); sg.transform.SetParent(emitter, false);
            smoke = MakePS(sg, smokeMat, life * 1.6f, life * 2.6f, d.flameSpeed * 0.45f, d.flameSpeed * 0.65f, 3f * scale, 5f * scale, -0.05f, 45f);
            Shape(smoke, d.breathAngle * 0.8f, 1.5f);
            Grow(smoke, 1f, 5f);
            Fade(smoke, new[] { new GradientColorKey(new Color(0.25f, 0.2f, 0.18f), 0f), new GradientColorKey(new Color(0.12f, 0.11f, 0.11f), 1f) },
                 new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0f, 0.25f), new GradientAlphaKey(0.55f, 0.45f), new GradientAlphaKey(0f, 1f) });
            Churn(smoke, 3f * scale);
            // embers
            var eg = new GameObject("embers"); eg.transform.SetParent(emitter, false);
            embers = MakePS(eg, emberMat, life * 1.2f, life * 2f, d.flameSpeed * 0.8f, d.flameSpeed * 1.3f, 0.25f, 0.6f, 0.35f, 70f);
            Shape(embers, d.breathAngle * 1.1f, 0.5f);
            Fade(embers, new[] { new GradientColorKey(new Color(1f, 0.85f, 0.4f), 0f), new GradientColorKey(new Color(1f, 0.35f, 0.05f), 1f) },
                 new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(0f, 1f) });
            // flame core sheets
            for (int i = 0; i < 3; i++)
            {
                var g = new GameObject("sheet" + i); g.transform.SetParent(emitter, false);
                g.transform.localRotation = Quaternion.Euler(0, 0, i * 60f);
                g.AddComponent<MeshFilter>().sharedMesh = SheetMesh(d.breathRange * 0.85f, Mathf.Tan(d.breathAngle * Mathf.Deg2Rad) * d.breathRange * 0.7f);
                var mr = g.AddComponent<MeshRenderer>(); mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; mr.receiveShadows = false;
                var m = new Material(fireMat); m.mainTexture = FlameTex(); mr.sharedMaterial = m;
                sheets.Add(g.transform); sheetMats.Add(m);
                g.SetActive(false);
            }
            lightA = MakeLight("fireA", 2.2f, d.breathRange * 0.7f);
            lightB = MakeLight("fireB", 3.0f, d.breathRange * 0.9f);
            rootGo.SetActive(false);
        }

        Light MakeLight(string n, float intensity, float range)
        {
            var g = new GameObject(n); g.transform.SetParent(emitter, false);
            var l = g.AddComponent<Light>(); l.type = LightType.Point; l.color = new Color(1f, 0.55f, 0.18f); l.intensity = intensity; l.range = range; l.shadows = LightShadows.None;
            return l;
        }

        static void Mats()
        {
            if (fireMat != null) return;
            Shader add = Shader.Find("KSP/Particles/Additive") ?? Shader.Find("Legacy Shaders/Particles/Additive") ?? Shader.Find("Particles/Additive");
            Material smokeSrc = CreatureEffects.ParticleMaterial("smoke");
            fireMat = new Material(add); fireMat.mainTexture = smokeSrc != null ? smokeSrc.mainTexture : null;      // billow lobes, added up: flame
            if (fireMat.HasProperty("_TintColor")) fireMat.SetColor("_TintColor", new Color(0.5f, 0.5f, 0.5f, 0.5f));
            smokeMat = smokeSrc;
            emberMat = CreatureEffects.ParticleMaterial("motes");
        }

        static ParticleSystem MakePS(GameObject go, Material mat, float life0, float life1, float sp0, float sp1, float sz0, float sz1, float gravity, float rate)
        {
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = true; main.playOnAwake = false; main.duration = 1f;
            main.startLifetime = new ParticleSystem.MinMaxCurve(life0, life1);
            main.startSpeed = new ParticleSystem.MinMaxCurve(sp0, sp1);
            main.startSize = new ParticleSystem.MinMaxCurve(sz0, sz1);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            main.gravityModifier = gravity;
            main.simulationSpace = ParticleSystemSimulationSpace.Custom;
            main.maxParticles = 1500;
            var em = ps.emission; em.rateOverTime = rate;
            var rot = ps.rotationOverLifetime; rot.enabled = true; rot.z = new ParticleSystem.MinMaxCurve(-1.5f, 1.5f);
            var r = go.GetComponent<ParticleSystemRenderer>(); r.sharedMaterial = mat; r.renderMode = ParticleSystemRenderMode.Billboard;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; r.receiveShadows = false; r.maxParticleSize = 4f;
            return ps;
        }

        static void Shape(ParticleSystem ps, float angle, float radius)
        {
            var sh = ps.shape; sh.enabled = true; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = angle; sh.radius = radius;
        }

        static void Grow(ParticleSystem ps, float a, float b)
        {
            var s = ps.sizeOverLifetime; s.enabled = true;
            s.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, a / b), new Keyframe(0.35f, 0.55f), new Keyframe(1f, 1f)));
            var m = ps.main; m.startSizeMultiplier *= b;
        }

        static void Fade(ParticleSystem ps, GradientColorKey[] c, GradientAlphaKey[] a)
        {
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient(); g.SetKeys(c, a); col.color = g;
            var vel = ps.limitVelocityOverLifetime; vel.enabled = true; vel.dampen = 0.08f; vel.limit = 1f;   // the front slows as it spreads
        }

        static void Churn(ParticleSystem ps, float strength)
        {
            var n = ps.noise; n.enabled = true; n.strength = strength; n.frequency = 0.35f; n.scrollSpeed = 1.2f; n.quality = ParticleSystemNoiseQuality.Low;
        }

        /// <summary>A flat, tapering flame sheet along +Z: narrow at the muzzle, widest two-thirds out, ragged at the end.</summary>
        static Mesh SheetMesh(float length, float width)
        {
            const int ROWS = 12;
            var v = new List<Vector3>(); var uv = new List<Vector2>(); var col = new List<Color>(); var tri = new List<int>();
            for (int j = 0; j <= ROWS; j++)
            {
                float t = j / (float)ROWS;
                float w = width * (0.08f + 0.92f * Mathf.Sin(Mathf.Clamp01(t / 0.75f) * Mathf.PI * 0.5f));
                float a = Mathf.SmoothStep(0f, 1f, t / 0.05f) * (1f - Mathf.SmoothStep(0.55f, 1f, t));
                Color c = Color.Lerp(new Color(1f, 0.9f, 0.6f), new Color(1f, 0.35f, 0.08f), t); c.a = a;
                v.Add(new Vector3(-w, 0, length * t)); v.Add(new Vector3(w, 0, length * t));
                uv.Add(new Vector2(0, t)); uv.Add(new Vector2(1, t)); col.Add(c); col.Add(c);
                if (j > 0) { int b = (j - 1) * 2; tri.AddRange(new[] { b, b + 2, b + 1, b + 1, b + 2, b + 3 }); }
            }
            var m = new Mesh(); m.SetVertices(v); m.SetUVs(0, uv); m.SetColors(col); m.SetTriangles(tri, 0); m.RecalculateBounds();
            return m;
        }

        /// <summary>Tileable flame turbulence: bright licks along the axis with a soft, ragged edge.</summary>
        static Texture2D FlameTex()
        {
            if (flameTex != null) return flameTex;
            const int W = 64, H = 256;
            var tex = new Texture2D(W, H, TextureFormat.RGBA32, true);
            var rnd = new System.Random(4242);
            int[] gw = { 4, 8, 16 }; int[] gh = { 16, 32, 64 }; float[] amp = { 0.55f, 0.3f, 0.15f };
            var lat = new float[3][,];
            for (int o = 0; o < 3; o++) { lat[o] = new float[gw[o], gh[o]]; for (int x = 0; x < gw[o]; x++) for (int y = 0; y < gh[o]; y++) lat[o][x, y] = (float)rnd.NextDouble(); }
            for (int y = 0; y < H; y++)
                for (int x = 0; x < W; x++)
                {
                    float u = x / (float)W, vv = y / (float)H, n = 0;
                    for (int o = 0; o < 3; o++)
                    {
                        float fx = u * gw[o], fy = vv * gh[o];
                        int x0 = (int)fx, y0 = (int)fy; float tx = fx - x0, ty = fy - y0;
                        tx = tx * tx * (3 - 2 * tx); ty = ty * ty * (3 - 2 * ty);
                        int x1 = (x0 + 1) % gw[o], y1 = (y0 + 1) % gh[o]; x0 %= gw[o]; y0 %= gh[o];
                        n += Mathf.Lerp(Mathf.Lerp(lat[o][x0, y0], lat[o][x1, y0], tx), Mathf.Lerp(lat[o][x0, y1], lat[o][x1, y1], tx), ty) * amp[o];
                    }
                    float d = Mathf.Abs(u - 0.5f) * 2f;
                    float edge = 0.5f + 0.5f * n;
                    float a = Mathf.Clamp01(1f - Mathf.SmoothStep(edge * 0.3f, edge, d)) * Mathf.Clamp01((n - 0.2f) * 2.2f);
                    float hot = Mathf.Clamp01(1.2f - d * 1.4f) * (0.7f + 0.3f * n);
                    tex.SetPixel(x, y, new Color(1f, 0.55f + 0.45f * hot, 0.25f + 0.6f * hot * hot, a));
                }
            tex.wrapMode = TextureWrapMode.Repeat; tex.Apply(true);
            return flameTex = tex;
        }

        public void Begin(Vessel v)
        {
            target = v; active = true; t = 0f; tick = 0f; fireTick = 0f;
            rootGo.SetActive(true);
            foreach (var s in sheets) s.gameObject.SetActive(true);
            CancelInvoke("Park");
            foreach (var ps in new[] { core, smoke, embers })
            {
                var main = ps.main; main.customSimulationSpace = owner.transform;
                var em = ps.emission; em.enabled = true;
                ps.Play();
            }
            Aim(v);
            if (owner.IsNear(4000f)) XenoShake.Impulse(owner.transform.position, 600f, 0.35f);
        }

        public void End()
        {
            active = false;
            foreach (var ps in new[] { core, smoke, embers }) { var em = ps.emission; em.enabled = false; }
            foreach (var s in sheets) s.gameObject.SetActive(false);
            if (lightA != null) lightA.enabled = false; if (lightB != null) lightB.enabled = false;
            Invoke("Park", 4f);
        }

        void Park()
        {
            if (active) return;
            foreach (var ps in new[] { core, smoke, embers }) { ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear); var em = ps.emission; em.enabled = true; }
            rootGo.SetActive(false);
        }

        /// <summary>Point the jet: at the target if it is within 40 degrees of where the head points, else straight ahead.</summary>
        public void Aim(Vessel v)
        {
            Vector3 fwd = HeadForward;
            if (v != null && v.loaded)
            {
                Vector3 to = ((Vector3)(v.CoM - MuzzlePos)).normalized;
                float ang = Vector3.Angle(fwd, to);
                aim = ang < 40f ? to : Vector3.RotateTowards(fwd, to, 40f * Mathf.Deg2Rad, 0f);
            }
            else aim = fwd;
        }

        void LateUpdate()
        {
            if (owner == null || !rootGo.activeSelf) return;
            emitter.position = MuzzlePos;
            emitter.rotation = Quaternion.LookRotation(aim, owner.transform.up);
            if (!active) return;
            t += Time.deltaTime;
            float flick = 0.75f + 0.25f * Mathf.PerlinNoise(Time.time * 9f, 0.3f);
            float ramp = Mathf.Clamp01(t / 0.25f);
            if (lightA != null) { lightA.enabled = owner.Lod <= 1; lightA.intensity = 2.2f * flick * ramp; lightA.transform.localPosition = Vector3.forward * 4f; }
            if (lightB != null) { lightB.enabled = owner.Lod <= 1; lightB.intensity = 3f * flick * ramp; lightB.transform.localPosition = Vector3.forward * info.breathRange * 0.6f * ramp; }
            Camera cam = FlightCamera.fetch != null ? FlightCamera.fetch.mainCamera : Camera.main;
            for (int i = 0; i < sheets.Count; i++)
            {
                // the sheets roll about the jet's axis so one always faces the camera edge-on as little as possible
                float baseRoll = i * 60f;
                if (cam != null)
                {
                    Vector3 toCam = emitter.InverseTransformDirection(cam.transform.position - emitter.position); toCam.z = 0;
                    if (toCam.sqrMagnitude > 1e-4f) baseRoll += Mathf.Atan2(toCam.y, toCam.x) * Mathf.Rad2Deg - 90f;
                }
                sheets[i].localRotation = Quaternion.Euler(0, 0, baseRoll);
                sheets[i].localScale = new Vector3(1f, 1f, ramp * (0.92f + 0.08f * flick));
                sheetMats[i].mainTextureOffset = new Vector2(0.17f * i, -(Time.time * (1.1f + 0.25f * i)) % 1f);
            }
        }

        void Update()
        {
            if (!active || owner == null) return;
            tick -= Time.deltaTime; fireTick -= Time.deltaTime;
            if (tick > 0f) return;
            tick = 0.1f;
            float reach = info.breathRange * Mathf.Clamp01(t / 0.6f + 0.2f);       // the front takes a moment to get there
            Vector3 o = MuzzlePos, ax = aim;
            float tanA = Mathf.Tan(info.breathAngle * Mathf.Deg2Rad);
            // the ground blocks the jet (and catches fire)
            RaycastHit hit;
            float block = reach;
            if (Geo.RaycastScenery(o, ax, out hit, reach)) { block = hit.distance; if (fireTick <= 0f) { fireTick = 0.6f; DragonGroundFire.Spawn(owner.body, hit.point, info, owner.def.displayName); } }
            string by = owner.def.displayName + "'s fire";
            foreach (Vessel v in FlightGlobals.VesselsLoaded)
            {
                if (v == null || v.mainBody != owner.body || v.parts == null) continue;
                if (((Vector3)v.CoM - o).magnitude > block + 40f) continue;
                foreach (Part p in v.parts)
                {
                    if (p == null) continue;
                    Vector3 r = p.transform.position - o;
                    float along = Vector3.Dot(r, ax);
                    if (along < 0f || along > block + 1.5f) continue;
                    float perp = (r - ax * along).magnitude;
                    float rad = 1.2f + along * tanA;
                    if (perp > rad) continue;
                    float k = (1f - 0.55f * along / info.breathRange) * (1f - 0.5f * perp / rad);
                    bool kerbal = v.isEVA;
                    XenoCombat.DamagePart(p, (kerbal ? info.kerbalDps : info.breathDps) * 0.1f * k, by);
                    if (!kerbal) p.skinTemperature += info.heat * 0.1f * k;
                }
            }
            var targets = XenoCombat.Targets;
            for (int i = targets.Count - 1; i >= 0; i--)
            {
                if (i >= targets.Count) continue;
                var h = targets[i];
                if (h == null || h.Dead || ReferenceEquals(h, owner.health)) continue;
                Vector3 r = h.Centre - o;
                float along = Vector3.Dot(r, ax);
                if (along < 0f || along > block + h.Radius) continue;
                if ((r - ax * along).magnitude > 1.2f + along * tanA + h.Radius) continue;
                h.TakeDamage(info.creatureDps * 0.1f, h.Centre, null, false, "fire");
            }
        }

        void OnDestroy() { if (rootGo != null) Destroy(rootGo); }
    }

    /// <summary>A patch of burning ground left by dragon fire: flames and smoke for a few seconds, hurting what stands in it.</summary>
    public class DragonGroundFire : MonoBehaviour
    {
        CelestialBody body; DragonInfo info; string by; Vector3d rel; float t, tick;
        ParticleSystem flames, smoke;
        static readonly List<DragonGroundFire> live = new List<DragonGroundFire>();
        static Material fireMat;

        public static void Spawn(CelestialBody body, Vector3 at, DragonInfo info, string who)
        {
            for (int i = live.Count - 1; i >= 0; i--)
            {
                if (live[i] == null) { live.RemoveAt(i); continue; }
                if ((live[i].transform.position - at).magnitude < info.groundFireRadius * 0.9f) { live[i].t = Mathf.Min(live[i].t, 1f); return; }   // already burning here: keep it going
            }
            if (live.Count >= 14) { var old = live[0]; live.RemoveAt(0); if (old != null) old.t = old.info.groundFireTime; }
            var go = new GameObject("XenoDragonGroundFire");
            go.transform.position = at;
            var f = go.AddComponent<DragonGroundFire>();
            f.body = body; f.info = info; f.by = who + "'s fire"; f.rel = (Vector3d)at - body.position;
            Vector3 up = Geo.Up(body, at);
            go.transform.rotation = Quaternion.FromToRotation(Vector3.up, up);
            if (fireMat == null)
            {
                Shader add = Shader.Find("KSP/Particles/Additive") ?? Shader.Find("Legacy Shaders/Particles/Additive") ?? Shader.Find("Particles/Additive");
                fireMat = new Material(add); var sm = CreatureEffects.ParticleMaterial("smoke"); fireMat.mainTexture = sm != null ? sm.mainTexture : null;
            }
            f.flames = Make(go, fireMat, 0.6f, 1.3f, 2f, 5f, 1.2f, 3f, -0.4f, 30f, info.groundFireRadius * 0.6f,
                new Color(1f, 0.6f, 0.15f, 0.9f), new Color(0.6f, 0.12f, 0.03f, 0f));
            f.smoke = Make(go, CreatureEffects.ParticleMaterial("smoke"), 3f, 6f, 2f, 4f, 3f, 7f, -0.08f, 6f, info.groundFireRadius * 0.7f,
                new Color(0.16f, 0.14f, 0.13f, 0.6f), new Color(0.3f, 0.3f, 0.3f, 0f));
            live.Add(f);
        }

        static ParticleSystem Make(GameObject go, Material mat, float l0, float l1, float s0, float s1, float z0, float z1, float grav, float rate, float radius, Color a, Color b)
        {
            var g = new GameObject("ps"); g.transform.SetParent(go.transform, false);
            g.transform.localRotation = Quaternion.Euler(-90f, 0, 0);                  // emit upward
            var ps = g.AddComponent<ParticleSystem>(); ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main; main.loop = true; main.playOnAwake = false; main.duration = 1f;
            main.startLifetime = new ParticleSystem.MinMaxCurve(l0, l1); main.startSpeed = new ParticleSystem.MinMaxCurve(s0, s1);
            main.startSize = new ParticleSystem.MinMaxCurve(z0, z1); main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            main.gravityModifier = grav; main.simulationSpace = ParticleSystemSimulationSpace.Local; main.maxParticles = 300;
            var em = ps.emission; em.rateOverTime = rate;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Circle; sh.radius = radius;
            var col = ps.colorOverLifetime; col.enabled = true; var gr = new Gradient();
            gr.SetKeys(new[] { new GradientColorKey(a, 0f), new GradientColorKey(b, 1f) }, new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(a.a, 0.12f), new GradientAlphaKey(0f, 1f) });
            col.color = gr;
            var r = g.GetComponent<ParticleSystemRenderer>(); r.sharedMaterial = mat; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; r.receiveShadows = false;
            ps.Play();
            return ps;
        }

        void Update()
        {
            if (body == null) { Destroy(gameObject); return; }
            transform.position = body.position + rel;
            t += Time.deltaTime; tick += Time.deltaTime;
            if (t > info.groundFireTime)
            {
                if (flames != null) { var em = flames.emission; em.rateOverTime = 0f; }
                if (smoke != null) { var em = smoke.emission; em.rateOverTime = 0f; }
                live.Remove(this); Destroy(gameObject, 6f); enabled = false; return;
            }
            if (tick < 0.5f) return;
            tick = 0f;
            foreach (Vessel v in FlightGlobals.VesselsLoaded)
            {
                if (v == null || v.parts == null) continue;
                if (((Vector3)v.CoM - transform.position).magnitude > info.groundFireRadius + 30f) continue;
                foreach (Part p in v.parts)
                    if (p != null && (p.transform.position - transform.position).magnitude < info.groundFireRadius)
                    {
                        XenoCombat.DamagePart(p, info.groundFireDps * 0.5f, by);
                        if (!v.isEVA) p.skinTemperature += info.heat * 0.15f;
                    }
            }
        }

        void OnDestroy() { live.Remove(this); }
    }
}

namespace Xenobiology
{
    /// <summary>Taking coins from a lair's HOARD (the field kit's "Take from the Hoard"), and waking its keeper.</summary>
    public static class DragonHoard
    {
        static readonly Dictionary<LairInstance, List<Transform>> spots = new Dictionary<LairInstance, List<Transform>>();

        static List<Transform> Spots(LairInstance l)
        {
            List<Transform> s;
            if (spots.TryGetValue(l, out s) && s != null) return s;
            s = new List<Transform>();
            foreach (Transform t in l.GetComponentsInChildren<Transform>(true))
                if (t.name.StartsWith("hoard_", StringComparison.OrdinalIgnoreCase)) s.Add(t);
            spots[l] = s;
            return s;
        }

        /// <summary>The lair whose hoard is within reach of this kerbal, if any.</summary>
        public static LairInstance Near(Vessel v)
        {
            var lm = LairManager.Instance;
            if (lm == null || v == null) return null;
            LairInstance l = lm.NearestLoaded(v, 900);
            if (l == null || l.def.hoard == null) return null;
            Vector3 p = v.GetWorldPos3D();
            foreach (var t in Spots(l)) if (t != null && (t.position - p).magnitude < l.def.hoard.range) return l;
            return null;
        }

        static string Coin(LairInstance l, bool gold)
        {
            var h = l.def.hoard;
            string named = gold ? h.goldPart : h.silverPart;
            if (!string.IsNullOrEmpty(named)) return named;
            GoodDef best = null;
            foreach (var g in XenoTrade.Goods.Values)
            {
                if (!g.IsCoin || (!string.IsNullOrEmpty(g.body) && g.body != l.body.name)) continue;
                if (best == null || (gold ? g.currency > best.currency : g.currency < best.currency)) best = g;
            }
            return best != null ? best.part : null;
        }

        public static void Take(LairInstance l, Vessel v, Part kerbal)
        {
            var h = l.def.hoard;
            LairRecord rec = LairManager.Site(l.def);
            int goldLeft = h.gold - (rec != null ? rec.goldTaken : 0), silverLeft = h.silver - (rec != null ? rec.silverTaken : 0);
            if (goldLeft <= 0 && silverLeft <= 0) { ScreenMessages.PostScreenMessage("Nothing is left here but scorched stone.", 4f, ScreenMessageStyle.UPPER_CENTER); return; }
            var inv = XenoTrade.Inventory(kerbal);
            if (inv == null) { ScreenMessages.PostScreenMessage("Nowhere to put it - this kerbal has no inventory.", 3f, ScreenMessageStyle.UPPER_CENTER); return; }
            var rnd = new System.Random(Environment.TickCount);
            int g = Math.Min(goldLeft, rnd.Next(h.grabGold0, h.grabGold1 + 1)), s = Math.Min(silverLeft, rnd.Next(h.grabSilver0, h.grabSilver1 + 1));
            string gp = Coin(l, true), spn = Coin(l, false);
            int gotG = g > 0 && gp != null ? XenoTrade.Add(inv, gp, g) : 0;
            int gotS = s > 0 && spn != null && spn != gp ? XenoTrade.Add(inv, spn, s) : 0;
            if (gotG + gotS == 0) { ScreenMessages.PostScreenMessage("Your pockets are full.", 3f, ScreenMessageStyle.UPPER_CENTER); return; }
            if (rec != null)
            {
                bool first = rec.goldTaken + rec.silverTaken == 0;
                rec.goldTaken += gotG; rec.silverTaken += gotS; rec.lastLootUT = Planetarium.GetUniversalTime();
                if (first && !string.IsNullOrEmpty(h.message)) ScreenMessages.PostScreenMessage("<color=#FFD27F>" + h.message + "</color>", 7f, ScreenMessageStyle.UPPER_CENTER);
            }
            ScreenMessages.PostScreenMessage(string.Format("<color=#FFD27F>{0} scoops up {1} gold and {2} silver.</color>", v.vesselName, gotG, gotS), 4f, ScreenMessageStyle.UPPER_LEFT);
            var keeper = l.resident;
            if (keeper != null && keeper.def.dragon != null) keeper.DragonProvoke(v, true);
            XenoLog.Info(string.Format("Hoard {0}: {1} took {2} gold, {3} silver ({4}/{5} gold, {6}/{7} silver gone)", l.def.name, v.vesselName, gotG, gotS,
                rec != null ? rec.goldTaken : 0, h.gold, rec != null ? rec.silverTaken : 0, h.silver));
        }
    }
}
