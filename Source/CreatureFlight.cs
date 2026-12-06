using System;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Energy flight for gliders: the flight path angle (gamma) is steered, and airspeed follows from gravity and
    /// drag instead of being set directly. Diving trades height for speed, pulling up trades speed back for height,
    /// so a rider can dive, zoom-climb over a ridge, or stall by pulling too hard.
    ///   drag      tuned so a trimmed glide settles at cruiseSpeed while sinking at sinkRate, and a full dive
    ///             (diveAngle) settles at diveSpeed. diveSpeed above maxSpeed is overspeed: only reachable diving.
    ///   stall     below minSpeed the nose drops on its own until airspeed comes back
    ///   banking   turns cost energy; fast turns are wider
    ///   ridgeLift flying low toward rising ground gives an updraft (riders and AI)
    ///   stoops    AI flyers with diveSpeed spiral up, fold into a dive and pull out above the ground
    /// Used for every ridden flyer and for AI stoops; ordinary AI gliding keeps the simple model in ThinkAir.
    /// FLIGHT keys: diveSpeed, diveAngle, pullUpAngle, pitchRate, stoopChance, ridgeLift.
    /// </summary>
    public partial class CreatureController
    {
        float gamma;                 // flight path angle, degrees (+ climbing)
        float fold;                  // 0 wings open .. 1 folded into a dive (low drag)
        int lastEnergyFrame = -10;
        bool energyFlight;           // speed is owned by EnergyGlide this frame (Move does not ease it)
        int stoopPhase;              // 0 none, 1 climbing to the top, 2 diving, 3 pulling out
        float stoopTimer, stoopCooldown = 8f, streakTimer, ridgeTimer, ridgeV;
        double stoopTop;

        public float Airspeed { get { return Mathf.Sqrt(speed * speed + vSpeed * vSpeed); } }
        public float PathAngle { get { return gamma; } }
        public bool EnergyFlight { get { return energyFlight; } }
        float DiveTerminal { get { var f = def.flight; return f.diveSpeed > 0f ? Mathf.Max(f.diveSpeed, f.cruiseSpeed + 1f) : f.maxSpeed; } }
        public bool Overspeed { get { return airborne && def.flight != null && Airspeed > def.flight.maxSpeed * 1.03f; } }
        public bool Stalling { get { return airborne && energyFlight && def.flight != null && Airspeed < def.flight.minSpeed; } }
        /// <summary>Steep dive or an AI stoop: the rig plays diveAnim (if the model has one) instead of glideAnim.</summary>
        public bool Diving
        {
            get
            {
                if (!airborne || state != CreatureState.Glide || def.flight == null) return false;
                if (stoopPhase == 2) return true;
                return energyFlight && gamma < -Mathf.Max(25f, def.flight.diveAngle * 0.55f);
            }
        }

        float LocalG { get { double r = body.Radius + alt; return (float)(body.gravParameter / (r * r)); } }

        /// <param name="pitchCmd">+1 full dive .. 0 trim .. -1 full pull-up</param>
        /// <param name="turnCmd">-1..1 bank (riders; costs energy)</param>
        void EnergyGlide(float dt, float pitchCmd, float turnCmd, bool flap)
        {
            var f = def.flight;
            float g = LocalG;
            float V = Airspeed;
            if (Time.frameCount - lastEnergyFrame > 3)
            { gamma = Mathf.Atan2(vSpeed - ridgeV, Mathf.Max(0.5f, speed)) * Mathf.Rad2Deg; fold = 0f; }   // pick up the current path
            lastEnergyFrame = Time.frameCount;
            energyFlight = true;

            float cruise = Mathf.Max(1f, f.cruiseSpeed);
            float trim = -Mathf.Asin(Mathf.Clamp(f.sinkRate / cruise, 0.005f, 0.9f)) * Mathf.Rad2Deg;
            float tgt = pitchCmd >= 0f ? Mathf.Lerp(trim, -f.diveAngle, pitchCmd) : Mathf.Lerp(trim, f.pullUpAngle, -pitchCmd);
            if (V < f.minSpeed)
            {   // stall: the nose falls through whatever the rider asks for
                float s = Mathf.Clamp01((f.minSpeed - V) / (f.minSpeed * 0.5f));
                tgt = Mathf.Min(tgt, Mathf.Lerp(trim, -f.diveAngle * 0.8f, s));
            }
            float bend = f.pitchRate * Mathf.Clamp(V / cruise, 0.5f, 1.6f);   // more airflow, more authority
            gamma = Mathf.MoveTowards(gamma, tgt, bend * dt);

            // drag a*V^2: a blends from the glide value (cruise at trim) to the dive value (diveSpeed at diveAngle)
            float Vd = DiveTerminal;
            float aN = g * Mathf.Sin(-trim * Mathf.Deg2Rad) / (cruise * cruise);
            float aD = g * Mathf.Sin(f.diveAngle * Mathf.Deg2Rad) / (Vd * Vd);
            float steep = Mathf.Clamp01((-gamma + trim) / Mathf.Max(1f, f.diveAngle + trim));
            // wings stay tucked for a moment after a dive, so pulling out carries the speed into a real zoom climb
            fold = Mathf.Max(steep, fold - 0.45f * dt);
            if (V < f.cruiseSpeed) fold = Mathf.Min(fold, steep);
            float a = Mathf.Lerp(aN, aD, fold) * (1f + 0.5f * Mathf.Abs(turnCmd) * Mathf.Clamp01(V / cruise));
            if (V > f.maxSpeed && f.diveSpeed <= f.maxSpeed) a *= 1f + (V - f.maxSpeed) * 0.3f;   // no overspeed: hard limit
            V += (-g * Mathf.Sin(gamma * Mathf.Deg2Rad) - a * V * V) * dt;
            if (flap && stamina >= 1f)
            {
                stamina -= 1f; FlapPulse = 0.6f;
                V += f.flapImpulse * 0.5f;
                gamma = Mathf.Min(gamma + 14f, Mathf.Max(gamma, f.pullUpAngle));
            }
            V = Mathf.Max(0.5f, V);

            UpdateRidgeLift(dt);
            speed = V * Mathf.Cos(gamma * Mathf.Deg2Rad);
            vSpeed = V * Mathf.Sin(gamma * Mathf.Deg2Rad) + ridgeV;
            targetSpeed = speed;
            OverspeedStreaks(dt, V);
        }

        /// <summary>Updraft off rising ground ahead, for low flight. Smoothed; probed twice a second.</summary>
        void UpdateRidgeLift(float dt)
        {
            var f = def.flight;
            if (f == null || f.ridgeLift <= 0f) { ridgeV = 0f; return; }
            ridgeTimer -= dt;
            if (ridgeTimer <= 0f)
            {
                ridgeTimer = Lod == 0 ? 0.5f : 1.2f;
                double h = HeightAboveGround;
                float want = 0f;
                if (h < 90.0)
                {
                    double look = 35.0, la = lat, lo = lon;
                    Geo.Offset(body, ref la, ref lo, Math.Cos(heading * Geo.Deg2Rad) * look, Math.Sin(heading * Geo.Deg2Rad) * look);
                    double rise = (Geo.Terrain(body, la, lo) - groundAlt) / look;
                    if (rise > 0.1) want = f.ridgeLift * Mathf.Clamp01((float)(rise - 0.1) * 2.5f) * Mathf.Clamp01((float)(1.0 - h / 90.0) * 1.5f);
                }
                ridgeTarget = want;
            }
            ridgeV = Mathf.MoveTowards(ridgeV, ridgeTarget, 1.5f * dt);
        }
        float ridgeTarget;
        public float RidgeLift { get { return ridgeV; } }

        void OverspeedStreaks(float dt, float V)
        {
            if (Lod != 0 || !Overspeed) return;
            streakTimer -= dt;
            if (streakTimer > 0f) return;
            float over = Mathf.Clamp01((V - def.flight.maxSpeed) / Mathf.Max(1f, DiveTerminal - def.flight.maxSpeed));
            streakTimer = Mathf.Lerp(0.3f, 0.08f, over);
            Vector3 back = -transform.forward * def.size * 0.4f;
            Vector3 side = transform.right * def.size * 0.45f;
            var col = new Color(0.92f, 0.95f, 1f, 0.35f + 0.25f * over);
            XenoFx.Burst(transform.position + back + side, col, 2, 0.2f, 1f, 0.12f, 0.35f + 0.3f * over, 0f);
            XenoFx.Burst(transform.position + back - side, col, 2, 0.2f, 1f, 0.12f, 0.35f + 0.3f * over, 0f);
        }

        /// <summary>Ridden glide. W dives, S pulls up (flare), A/D bank, Space flaps.</summary>
        void RideGlide(float dt)
        {
            var f = def.flight; var m = def.mount;
            state = CreatureState.Glide;
            EnergyGlide(dt, input.throttle, input.turn, input.jump);
            // banked turn: tighter when slow, wider when fast
            float cruise = Mathf.Max(1f, f.cruiseSpeed);
            float rate = m.turnRate * 0.8f * Mathf.Clamp(Mathf.Sqrt(cruise / Mathf.Max(1f, Airspeed)), 0.55f, 1.25f);
            targetHeading = heading + input.turn * rate * dt;
            if (HeightAboveGround < 1.6 && vSpeed <= 0.5f) TouchDown();
        }

        /// <summary>Contact with the ground while gliding: a landing, or a hard one if it came in fast.</summary>
        void TouchDown()
        {
            var f = def.flight;
            float V = Airspeed;
            if (Ridden && (V > f.maxSpeed * 1.1f || vSpeed < -9f))
            {
                ScreenMessages.PostScreenMessage("<color=#FFB060>" + def.displayName + " slams into the ground!</color>", 3f, ScreenMessageStyle.UPPER_CENTER);
                XenoFx.Burst(transform.position, new Color(0.55f, 0.48f, 0.38f, 0.8f), 14, 2f, 6f, 0.4f, 1.4f, 2f);
                speed = Mathf.Min(speed, f.cruiseSpeed * 0.5f);
                stamina = 0f;
            }
            energyFlight = false; stoopPhase = 0;
            Enter(CreatureState.Landing, f.landTime);
        }

        float StoopChance
        {
            get
            {
                var f = def.flight;
                if (f.stoopChance >= 0f) return f.stoopChance;
                return f.diveSpeed > f.maxSpeed ? 0.25f : 0f;
            }
        }

        /// <returns>true while an AI stoop is in progress (ThinkAir's normal glide is skipped)</returns>
        bool ThinkStoop(float dt, bool threat, double tDist)
        {
            var f = def.flight;
            double h = HeightAboveGround;
            if (stoopPhase == 0)
            {
                energyFlight = false;
                if (stoopCooldown > 0f) { stoopCooldown -= dt; return false; }
                if (stateTimer > 0f || StoopChance <= 0f || glideTimer < 12f || threat) return false;
                stoopCooldown = Rand(10f, 25f);
                if (rng.NextDouble() >= StoopChance) return false;
                float g = LocalG, Vd = DiveTerminal;
                stoopTop = Math.Max(f.cruiseHeight * 2.5, Vd * Vd / (2f * g) * 0.8 + 30.0);
                stoopPhase = 1; stoopTimer = 25f;
                glideTimer = Mathf.Max(glideTimer, 20f);
            }
            stoopTimer -= dt;
            glideTimer = Mathf.Max(glideTimer, 3f);
            state = CreatureState.Glide;
            switch (stoopPhase)
            {
                case 1:     // spiral up (flapping), then fold
                    energyFlight = false;
                    targetSpeed = f.cruiseSpeed;
                    targetHeading = heading + 20f * dt;           // a wide climbing spiral
                    vSpeed = Mathf.MoveTowards(vSpeed, f.climbRate * 1.5f, 3f * dt);
                    if (threat && tDist < def.alertDistance) { stoopPhase = 0; return false; }
                    if (h >= stoopTop || stoopTimer <= 0f) { stoopPhase = 2; stoopTimer = 20f; targetHeading = heading; }
                    return true;
                case 2:     // the dive: pull out at terminal speed or when the ground comes up
                    {
                        targetHeading = heading;
                        EnergyGlide(dt, 1f, 0f, false);
                        float V = Airspeed;
                        float pullTime = (-gamma) / Mathf.Max(5f, f.pitchRate * Mathf.Clamp(V / Mathf.Max(1f, f.cruiseSpeed), 0.5f, 1.6f));
                        double need = V * Mathf.Sin(-gamma * Mathf.Deg2Rad) * pullTime * 0.65 + 12.0 + def.size;
                        double la = lat, lo = lon;
                        Geo.Offset(body, ref la, ref lo, Math.Cos(heading * Geo.Deg2Rad) * speed * 1.5, Math.Sin(heading * Geo.Deg2Rad) * speed * 1.5);
                        double clear = alt - Math.Max(Math.Max(groundAlt, Geo.Terrain(body, la, lo)), body.ocean ? 0.0 : double.MinValue);
                        if (V >= DiveTerminal * 0.92f || Math.Min(h, clear) < need || stoopTimer <= 0f) { stoopPhase = 3; stoopTimer = 15f; }
                        return true;
                    }
                case 3:     // pull out and zoom back up, then glide on
                    {
                        EnergyGlide(dt, gamma < 0f ? -1f : -0.45f, 0f, false);
                        if ((gamma >= 0f && Airspeed <= f.cruiseSpeed * 1.1f) || stoopTimer <= 0f)
                        { stoopPhase = 0; energyFlight = false; stateTimer = Rand(3f, 8f); }
                        return true;
                    }
            }
            stoopPhase = 0;
            return false;
        }
    }
}
