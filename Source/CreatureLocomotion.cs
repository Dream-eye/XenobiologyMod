using System;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Natural locomotion: a steering layer between what a creature decides (targetHeading / targetSpeed, set by
    /// Think and the behaviour blocks) and how it actually moves. Nothing here changes behaviour, only the path:
    ///   meander     a smooth per-creature heading wobble (Perlin), strong while wandering, weak when closing in;
    ///               small animals and swarms wobble faster
    ///   separation  neighbours within personal space push each other apart, so groups never collapse into a file
    ///   flanking    creatures chasing a vessel each take their own flank angle, fading as they close in: a swarm
    ///               fans out and surrounds instead of queueing behind its leader (see ThinkProvoked)
    ///   formation   followers hold slots that turn with the leader and slowly drift (see FollowLeader)
    ///   pace        per-creature speed bias and gentle surges; swarm insects and small creatures move in quick
    ///               stop-start bursts
    ///   whiskers    look-ahead terrain probes steer around near-vertical ground (cliffs, the walls of the hive
    ///               cathedrals) instead of walking up it
    ///   turning     turns build up and ease off (angular acceleration) rather than rotating at a constant rate
    /// Ridden, airborne, sessile, villager and lair-scripted creatures keep the old direct steering.
    /// Optional lifeform keys: meander (deg, default by state), maxSlope (rise/run, default 1.4 = 54 deg).
    /// </summary>
    public partial class CreatureController
    {
        float gaitSeed = -1f, speedBias = 1f, flank;
        float yawRate;
        float sepTimer, whiskerTimer, pauseTimer, pauseCooldown;
        double sepTurn, whiskerTurn;

        /// <summary>This creature's side in a pack chase: -1..1 (scaled to an angle off the direct bearing).</summary>
        public float FlankSide { get { if (gaitSeed < 0f) InitGait(); return flank; } }

        void InitGait()
        {
            gaitSeed = (float)(rng.NextDouble() * 1000.0);
            speedBias = Rand(0.86f, 1.14f);
            flank = Rand(-1f, 1f);
            pauseCooldown = Rand(1f, 4f);
        }

        bool NaturalSteering
        {
            get
            {
                if (Ridden || airborne || def.sessile || IsVillager || lair != null) return false;
                if (def.habitat == Habitat.Air) return false;
                if (state == CreatureState.Sleep || state == CreatureState.Underground || InAction) return false;
                return true;
            }
        }

        bool Insectlike { get { return def.swarm || def.size < 1.2f; } }

        /// <summary>The heading actually steered toward this frame (targetHeading plus meander, separation, whiskers).</summary>
        double SteerHeading(float dt)
        {
            if (gaitSeed < 0f) InitGait();
            if (!NaturalSteering) { sepTurn = whiskerTurn = 0; return targetHeading; }
            float t = Time.time;
            float amp;
            switch (state)
            {
                case CreatureState.Wander: amp = 26f; break;
                case CreatureState.Follow: amp = 16f; break;
                case CreatureState.Flee: amp = 14f; break;
                case CreatureState.Approach: amp = 12f; break;
                default: amp = 8f; break;
            }
            if (Provoked) amp = 11f;
            if (def.meander >= 0f) amp *= def.meander / 26f;
            if (def.swarm) amp *= 1.35f;
            float freq = (Insectlike ? 0.5f : 0.16f) * Mathf.Clamp(2.5f / Mathf.Max(0.3f, def.size), 0.5f, 2.2f);
            float n = (Mathf.PerlinNoise(gaitSeed, t * freq) - 0.5f) * 2f
                    + 0.4f * (Mathf.PerlinNoise(gaitSeed + 37.1f, t * freq * 3.1f) - 0.5f) * 2f;
            double h = targetHeading + n * amp;

            if (Lod <= 1)
            {
                sepTimer -= dt;
                if (sepTimer <= 0f) { sepTimer = Lod == 0 ? 0.25f + Rand(0f, 0.1f) : 0.6f; UpdateSeparation(); }
                if (!Swimming)
                {
                    whiskerTimer -= dt;
                    if (whiskerTimer <= 0f) { whiskerTimer = Lod == 0 ? 0.35f + Rand(0f, 0.1f) : 0.9f; UpdateWhiskers(); }
                }
                else whiskerTurn = 0;
            }
            else { sepTurn = 0; whiskerTurn = 0; }
            return h + sepTurn + whiskerTurn;
        }

        /// <summary>Multiplier on targetSpeed: per-creature pace, gentle surges, insect stop-start bursts.</summary>
        float PaceFactor(float dt)
        {
            if (!NaturalSteering) return 1f;
            float t = Time.time;
            float f = speedBias * (1f + 0.12f * (Mathf.PerlinNoise(gaitSeed + 91.3f, t * 0.35f) - 0.5f) * 2f);
            if (Insectlike && state != CreatureState.Flee)
            {
                if (pauseTimer > 0f) { pauseTimer -= dt; return f * 0.08f; }
                pauseCooldown -= dt;
                if (pauseCooldown <= 0f)
                {
                    pauseTimer = Rand(0.12f, 0.45f);
                    pauseCooldown = Provoked ? Rand(1.2f, 3f) : Rand(1.5f, 5f);
                }
                else if (pauseCooldown < 0.4f) f *= 1.25f;          // a dart just before stopping
            }
            return f;
        }

        void UpdateSeparation()
        {
            sepTurn = 0;
            var sp = XenoSpawner.Instance;
            if (sp == null) return;
            float R = Mathf.Max(def.size * 1.7f, def.swarm ? def.size * 2.2f + 0.8f : 1.5f);
            Vector3 me = transform.position;
            double rn = 0, re = 0; int k = 0;
            var list = sp.Creatures;
            for (int i = 0; i < list.Count; i++)
            {
                var c = list[i];
                if (c == null || c == this || c.body != body || c.airborne) continue;
                float rr = Mathf.Max(R, c.def.size * 1.2f);
                if ((c.transform.position - me).sqrMagnitude > rr * rr) continue;
                if (c.health != null && c.health.Dead) continue;
                double n, e; Geo.Delta(body, lat, lon, c.lat, c.lon, out n, out e);
                double d = Math.Sqrt(n * n + e * e);
                if (d < 1e-3) { n = Rand(-1f, 1f); e = Rand(-1f, 1f); d = 1; }
                double w = 1.0 - d / rr; w *= w;
                rn -= n / d * w; re -= e / d * w;
                if (++k >= 8) break;
            }
            if (k == 0) return;
            double mag = Math.Sqrt(rn * rn + re * re);
            if (mag < 1e-3) return;
            double away = Math.Atan2(re, rn) * Geo.Rad2Deg;
            double dh = Mathf.DeltaAngle((float)heading, (float)away);
            sepTurn = Math.Max(-75.0, Math.Min(75.0, dh * Math.Min(1.0, mag) * 0.7));
        }

        double SlopeAhead(double hdg, double dist)
        {
            double la = lat, lo = lon;
            Geo.Offset(body, ref la, ref lo, Math.Cos(hdg * Geo.Deg2Rad) * dist, Math.Sin(hdg * Geo.Deg2Rad) * dist);
            return Math.Abs(Geo.Terrain(body, la, lo) - groundAlt) / dist;
        }

        void UpdateWhiskers()
        {
            if (speed < 0.3f) { whiskerTurn *= 0.5; return; }
            double look = Mathf.Clamp(speed * 1.6f + def.size, 3f, 30f);
            double maxS = def.maxSlope > 0f ? def.maxSlope : 1.4;
            double s0 = SlopeAhead(heading, look);
            if (s0 <= maxS) { whiskerTurn *= 0.5; if (Math.Abs(whiskerTurn) < 1) whiskerTurn = 0; return; }
            double sl = SlopeAhead(heading - 40, look), sr = SlopeAhead(heading + 40, look);
            double turn = 60.0 * Math.Min(1.5, 0.6 + (s0 - maxS));
            if (sl > maxS && sr > maxS) turn = 120.0;                  // boxed in: turn well away
            whiskerTurn = sl <= sr ? -turn : turn;
        }

        /// <summary>Heading update with angular acceleration (natural creatures) or the old constant-rate turn.</summary>
        void TurnToward(double steer, float turnRate, float dt)
        {
            double dh = Mathf.DeltaAngle((float)heading, (float)steer);
            if (!NaturalSteering)
            {
                yawRate = 0f;
                heading = (heading + Mathf.Clamp((float)dh, -turnRate * dt, turnRate * dt) + 360.0) % 360.0;
                return;
            }
            float want = Mathf.Clamp((float)dh * 2.2f, -turnRate, turnRate);
            yawRate = Mathf.MoveTowards(yawRate, want, turnRate * (Insectlike ? 8f : 4f) * dt);
            heading = (heading + yawRate * dt + 360.0) % 360.0;
        }
    }
}
