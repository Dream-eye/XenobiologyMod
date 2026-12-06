using System;
using System.Collections.Generic;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Seamless procedural textures for the zoo grounds: basket-weave paving, flagstones, gravel, boardwalk planks, grass,
    /// ashlar stone and water. Each is generated once per game session, compressed to DXT1 and cached.
    /// UVs on the grounds are in metres divided by the tile size given here, so one texture repeat = Tile(key) metres.
    /// </summary>
    public static class ZooTex
    {
        static readonly Dictionary<string, Texture2D> cache = new Dictionary<string, Texture2D>();
        static readonly Dictionary<string, Material> mats = new Dictionary<string, Material>();
        const int N = 256;

        public static float Tile(string key)
        {
            switch (key)
            {
                case "flagstone": return 3f;
                case "grass": return 3f;
                case "water": return 6f;
                case "stone": return 2.5f;
                default: return 2f;
            }
        }

        // ------------------------------------------------------------------ noise (periodic, so the textures tile)

        static float Hash(int x, int y, int seed)
        {
            unchecked
            {
                uint h = (uint)(x * 374761393) + (uint)(y * 668265263) + (uint)(seed * 982451653);
                h = (h ^ (h >> 13)) * 1274126177u;
                h ^= h >> 16;
                return (h & 0xFFFFFF) / 16777215f;
            }
        }

        static int Wrap(int a, int p) { a %= p; return a < 0 ? a + p : a; }

        /// <summary>Value noise with period p cells across the tile; u, v in 0..1.</summary>
        static float VNoise(float u, float v, int p, int seed)
        {
            float x = u * p, y = v * p;
            int x0 = Mathf.FloorToInt(x), y0 = Mathf.FloorToInt(y);
            float fx = x - x0, fy = y - y0;
            fx = fx * fx * (3f - 2f * fx); fy = fy * fy * (3f - 2f * fy);
            float a = Hash(Wrap(x0, p), Wrap(y0, p), seed), b = Hash(Wrap(x0 + 1, p), Wrap(y0, p), seed);
            float c = Hash(Wrap(x0, p), Wrap(y0 + 1, p), seed), d = Hash(Wrap(x0 + 1, p), Wrap(y0 + 1, p), seed);
            return Mathf.Lerp(Mathf.Lerp(a, b, fx), Mathf.Lerp(c, d, fx), fy);
        }

        static float Fbm(float u, float v, int p0, int oct, int seed)
        {
            float s = 0f, amp = 0.5f, tot = 0f; int p = p0;
            for (int i = 0; i < oct; i++) { s += VNoise(u, v, p, seed + i * 17) * amp; tot += amp; amp *= 0.5f; p *= 2; }
            return s / tot;
        }

        static Color Jit(Color a, Color b, float t) { return Color.Lerp(a, b, Mathf.Clamp01(t)); }

        // ------------------------------------------------------------------ generators

        static Texture2D Make(string key, Func<int, int, Color> px)
        {
            Texture2D t;
            if (cache.TryGetValue(key, out t) && t != null) return t;
            t = new Texture2D(N, N, TextureFormat.RGB24, true) { name = "xenozoo_" + key, wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear, anisoLevel = 4 };
            var c = new Color[N * N];
            for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) c[y * N + x] = px(x, y);
            t.SetPixels(c);
            t.Apply(true);
            try { t.Compress(true); } catch (Exception e) { XenoLog.Dbg("zoo texture compress: " + e.Message); }
            t.Apply(false, true);
            return cache[key] = t;
        }

        public static Texture2D Get(string key)
        {
            switch (key)
            {
                case "flagstone": return Flagstone();
                case "gravel": return Gravel();
                case "boards": case "boardwalk": return Boards();
                case "grass": return Grass();
                case "stone": return Stone();
                case "water": return Water();
                default: return Paving();
            }
        }

        /// <summary>Basket-weave brick paving: 32 px cells (25 cm), alternately two bricks across or two bricks along.</summary>
        static Texture2D Paving()
        {
            Color m = new Color(0.33f, 0.31f, 0.28f);
            Color[] pal = { new Color(0.58f, 0.47f, 0.39f), new Color(0.66f, 0.56f, 0.46f), new Color(0.52f, 0.43f, 0.37f), new Color(0.70f, 0.62f, 0.52f), new Color(0.47f, 0.40f, 0.36f) };
            return Make("paving", (x, y) =>
            {
                int cx = x / 32, cy = y / 32, lx = x % 32, ly = y % 32;
                bool across = ((cx + cy) & 1) == 0;
                int half = across ? (ly < 16 ? 0 : 1) : (lx < 16 ? 0 : 1);
                int ex = across ? Math.Min(lx, 31 - lx) : Math.Min(lx % 16, 15 - lx % 16);
                int ey = across ? Math.Min(ly % 16, 15 - ly % 16) : Math.Min(ly, 31 - ly);
                int edge = Math.Min(ex, ey);
                float u = x / (float)N, v = y / (float)N;
                float grime = Fbm(u, v, 4, 4, 3);
                if (edge < 1) return m * (0.85f + grime * 0.3f);
                float h = Hash(cx * 2 + half, cy, 11);
                Color b = pal[(int)(h * pal.Length) % pal.Length];
                b = Jit(b, b * 0.82f, Fbm(u, v, 16, 3, 5));
                if (edge < 3) b *= 0.86f + edge * 0.04f;           // bevelled edges
                return b * (0.78f + grime * 0.4f);
            });
        }

        /// <summary>Irregular flagstones (jittered Voronoi cells, 8 x 8 per tile) in sandstone and grey.</summary>
        static Texture2D Flagstone()
        {
            const int G = 8;
            var pts = new Vector2[G, G];
            for (int i = 0; i < G; i++) for (int j = 0; j < G; j++) pts[i, j] = new Vector2(i + 0.15f + Hash(i, j, 41) * 0.7f, j + 0.15f + Hash(i, j, 43) * 0.7f);
            Color[] pal = { new Color(0.66f, 0.62f, 0.54f), new Color(0.58f, 0.56f, 0.52f), new Color(0.72f, 0.66f, 0.55f), new Color(0.54f, 0.52f, 0.50f), new Color(0.63f, 0.57f, 0.47f) };
            return Make("flagstone", (x, y) =>
            {
                float fx = x / (float)N * G, fy = y / (float)N * G;
                int ix = Mathf.FloorToInt(fx), iy = Mathf.FloorToInt(fy);
                float d1 = 1e9f, d2 = 1e9f; int bi = 0, bj = 0;
                for (int dj = -1; dj <= 1; dj++) for (int di = -1; di <= 1; di++)
                {
                    int ci = ix + di, cj = iy + dj;
                    Vector2 p = pts[Wrap(ci, G), Wrap(cj, G)] + new Vector2(ci - Wrap(ci, G), cj - Wrap(cj, G));
                    float d = (p - new Vector2(fx, fy)).sqrMagnitude;
                    if (d < d1) { d2 = d1; d1 = d; bi = Wrap(ci, G); bj = Wrap(cj, G); } else if (d < d2) d2 = d;
                }
                float gap = Mathf.Sqrt(d2) - Mathf.Sqrt(d1);
                float u = x / (float)N, v = y / (float)N;
                float n = Fbm(u, v, 8, 4, 9);
                if (gap < 0.06f) return new Color(0.30f, 0.30f, 0.27f) * (0.8f + n * 0.4f);
                Color b = pal[(int)(Hash(bi, bj, 47) * pal.Length) % pal.Length];
                b *= 0.82f + n * 0.3f;
                if (gap < 0.12f) b *= 0.88f;
                return b;
            });
        }

        static Texture2D Gravel()
        {
            return Make("gravel", (x, y) =>
            {
                float u = x / (float)N, v = y / (float)N;
                float n = Fbm(u, v, 8, 3, 21), s = Hash(x, y, 23), p = VNoise(u, v, 64, 25);
                Color b = Jit(new Color(0.55f, 0.51f, 0.44f), new Color(0.70f, 0.66f, 0.58f), n);
                if (p > 0.72f) b = Jit(b, new Color(0.78f, 0.75f, 0.68f), (p - 0.72f) * 4f);
                if (p < 0.22f) b *= 0.75f;
                return b * (0.85f + s * 0.25f);
            });
        }

        /// <summary>Weathered boardwalk planks running along v (20 px = 16 cm wide, 3 m long with staggered joints).</summary>
        static Texture2D Boards()
        {
            return Make("boards", (x, y) =>
            {
                int plank = x / 20, lx = x % 20;
                if (x >= 240) { plank = 12; lx = x - 240; }   // last plank fills the tile
                float off = Hash(plank, 0, 61) * N;
                int ly = (int)((y + off) % 192);
                float u = x / (float)N, v = y / (float)N;
                float grain = VNoise(u, v, 64, 63) * 0.6f + VNoise(u, v * 0.125f + plank * 0.37f, 32, 65) * 0.4f;
                Color b = Jit(new Color(0.40f, 0.29f, 0.19f), new Color(0.58f, 0.44f, 0.30f), Hash(plank, 3, 67) * 0.6f + grain * 0.5f);
                if (lx < 2 || ly < 2) return b * 0.35f;                         // gaps and joints
                if (lx < 3 || lx > 17) b *= 0.85f;
                if (ly > 2 && ly < 6 && (lx == 5 || lx == 14)) b *= 0.5f;         // nail heads
                return b * (0.85f + Fbm(u, v, 4, 3, 69) * 0.3f);
            });
        }

        static Texture2D Grass()
        {
            return Make("grass", (x, y) =>
            {
                float u = x / (float)N, v = y / (float)N;
                float n = Fbm(u, v, 4, 5, 71), b = VNoise(u, v, 64, 73), s = Hash(x, y, 75);
                Color c = Jit(new Color(0.20f, 0.33f, 0.12f), new Color(0.36f, 0.50f, 0.20f), n * 1.2f - 0.1f);
                c = Jit(c, new Color(0.44f, 0.52f, 0.24f), (b - 0.65f) * 3f);
                return c * (0.85f + s * 0.25f);
            });
        }

        /// <summary>Ashlar stone: courses 32 px (31 cm) high, blocks of random length, for bridges, rims and walls.</summary>
        static Texture2D Stone()
        {
            const int course = 32;
            var cuts = new List<int>[N / course];
            for (int r = 0; r < cuts.Length; r++)
            {   // block joints in [0, N): the bit before the first joint and after the last is one block across the seam
                var l = new List<int>(); int pos = 4 + (int)(Hash(r, 0, 81) * 40);
                while (pos < N - 30) { l.Add(pos); pos += 44 + (int)(Hash(r, l.Count, 83) * 46); }
                cuts[r] = l;
            }
            return Make("stone", (x, y) =>
            {
                int row = y / course, ly = y % course;
                var cl = cuts[row];
                int blk = 0, dx = 99;
                for (int i = 0; i < cl.Count; i++)
                {
                    int d = Math.Abs(x - cl[i]); d = Math.Min(d, N - d);
                    if (d < dx) dx = d;
                    if (cl[i] <= x) blk = i + 1;
                }
                if (blk == cl.Count) blk = 0;
                float u = x / (float)N, v = y / (float)N;
                float n = Fbm(u, v, 8, 4, 85);
                int edge = Math.Min(dx, Math.Min(ly, course - 1 - ly));
                if (edge < 2) return new Color(0.34f, 0.33f, 0.30f) * (0.8f + n * 0.3f);
                Color b = Jit(new Color(0.60f, 0.57f, 0.51f), new Color(0.72f, 0.68f, 0.60f), Hash(blk, row, 87));
                b *= 0.8f + n * 0.35f;
                if (edge < 4) b *= 0.9f;
                return b;
            });
        }

        static Texture2D Water()
        {
            return Make("water", (x, y) =>
            {
                float u = x / (float)N, v = y / (float)N;
                float n = Fbm(u, v, 4, 4, 91), r = VNoise(u, v, 16, 93);
                float caustic = Mathf.Pow(1f - Mathf.Abs(Mathf.Sin((n * 3f + r) * Mathf.PI * 2f)), 6f);
                Color c = Jit(new Color(0.07f, 0.19f, 0.22f), new Color(0.12f, 0.30f, 0.33f), n);
                return c + new Color(0.12f, 0.18f, 0.17f) * caustic;
            });
        }

        // ------------------------------------------------------------------ materials

        static Shader Find(params string[] names)
        {
            foreach (string n in names) { Shader s = Shader.Find(n); if (s != null) return s; }
            return null;
        }

        /// <summary>A lit material with one of the textures above (tinted).</summary>
        public static Material Mat(string key, Color tint)
        {
            string k = key + tint;
            Material m;
            if (mats.TryGetValue(k, out m) && m != null) return m;
            bool water = key == "water";
            m = new Material(water ? Find("KSP/Specular", "KSP/Diffuse", "Legacy Shaders/Specular") : Find("KSP/Diffuse", "Legacy Shaders/Diffuse", "Standard"));
            m.mainTexture = Get(key);
            m.color = tint;
            if (m.HasProperty("_Color")) m.SetColor("_Color", tint);
            if (water)
            {
                if (m.HasProperty("_SpecColor")) m.SetColor("_SpecColor", new Color(0.8f, 0.85f, 0.9f));
                if (m.HasProperty("_Shininess")) m.SetFloat("_Shininess", 0.25f);
            }
            return mats[k] = m;
        }

        public static Material Mat(string key) { return Mat(key, Color.white); }

        /// <summary>Falling water: translucent, its texture scrolled by ZooScrollUV.</summary>
        public static Material Falls()
        {
            Material m;
            if (mats.TryGetValue("falls", out m) && m != null) return m;
            m = new Material(Find("KSP/Alpha/Translucent", "Legacy Shaders/Transparent/Diffuse", "Sprites/Default"));
            m.mainTexture = Get("water");
            var c = new Color(0.75f, 0.9f, 0.95f, 0.55f);
            m.color = c; if (m.HasProperty("_Color")) m.SetColor("_Color", c);
            m.renderQueue = 3000;
            return mats["falls"] = m;
        }
    }

    /// <summary>Scrolls a material's texture (waterfalls).</summary>
    public class ZooScrollUV : MonoBehaviour
    {
        public Vector2 speed = new Vector2(0f, -0.6f);
        Renderer r; Material m;
        void Start() { r = GetComponent<Renderer>(); if (r != null) m = r.material; }
        void Update() { if (m != null) m.mainTextureOffset += speed * Time.deltaTime; }
    }
}
