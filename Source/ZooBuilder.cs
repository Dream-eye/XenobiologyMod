using System;
using System.Collections.Generic;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>Shared materials for the zoo's procedural build (KSP shaders, with Unity fallbacks).</summary>
    public static class ZooMat
    {
        static readonly Dictionary<string, Material> cache = new Dictionary<string, Material>();

        static Shader Find(params string[] names)
        {
            foreach (string n in names) { Shader s = Shader.Find(n); if (s != null) return s; }
            return null;
        }

        public static Material Solid(Color c)
        {
            string key = "s" + c;
            Material m;
            if (cache.TryGetValue(key, out m) && m != null) return m;
            m = new Material(Find("KSP/Diffuse", "Legacy Shaders/Diffuse", "Standard"));
            m.color = c;
            if (m.HasProperty("_Color")) m.SetColor("_Color", c);
            return cache[key] = m;
        }

        public static Material Glass(Color c)
        {
            string key = "g" + c;
            Material m;
            if (cache.TryGetValue(key, out m) && m != null) return m;
            m = new Material(Find("KSP/Alpha/Translucent", "Legacy Shaders/Transparent/Diffuse", "Sprites/Default"));
            m.color = c;
            if (m.HasProperty("_Color")) m.SetColor("_Color", c);
            m.renderQueue = 3000;
            return cache[key] = m;
        }

        public static Material Glow(Color c)
        {
            string key = "e" + c;
            Material m;
            if (cache.TryGetValue(key, out m) && m != null) return m;
            Shader sh = Find("KSP/Emissive/Diffuse");
            if (sh != null)
            {
                m = new Material(sh);
                m.SetColor("_Color", c);
                if (m.HasProperty("_EmissiveColor")) m.SetColor("_EmissiveColor", c);
            }
            else { m = new Material(Find("KSP/Unlit", "Unlit/Color", "Legacy Shaders/Diffuse")); m.color = c; }
            return cache[key] = m;
        }

        public static Material Picture(Texture2D tex)
        {
            if (tex == null) return Solid(new Color(0.2f, 0.22f, 0.25f));
            string key = "p" + tex.GetInstanceID();
            Material m;
            if (cache.TryGetValue(key, out m) && m != null) return m;
            m = new Material(Find("KSP/Unlit", "Unlit/Texture", "KSP/Diffuse"));
            m.mainTexture = tex;
            m.color = Color.white;
            return cache[key] = m;
        }

        // palette
        public static readonly Color Concrete = new Color(0.62f, 0.61f, 0.58f), Path = new Color(0.48f, 0.46f, 0.43f), Grass = new Color(0.33f, 0.46f, 0.24f),
            Sand = new Color(0.72f, 0.66f, 0.5f), Steel = new Color(0.36f, 0.38f, 0.41f), Wood = new Color(0.45f, 0.32f, 0.2f), Roof = new Color(0.25f, 0.42f, 0.35f),
            Dark = new Color(0.18f, 0.19f, 0.2f), Lamp = new Color(1f, 0.86f, 0.55f), LampOff = new Color(0.25f, 0.25f, 0.24f),
            WaterTint = new Color(0.25f, 0.55f, 0.7f, 0.35f), GlassTint = new Color(0.75f, 0.9f, 1f, 0.16f), NetTint = new Color(0.15f, 0.2f, 0.2f, 0.35f),
            DomeTint = new Color(0.7f, 0.95f, 0.85f, 0.14f), Buoy = new Color(0.95f, 0.55f, 0.15f);
    }

    /// <summary>
    /// Procedural building blocks in the site frame (see ZooSite): x right, y up, z toward the sea.
    /// Every collider goes on layer 15 (scenery) so kerbals, wheels and creature feet stand on it; anything that is
    /// not a floor is added to Geo.ProbeIgnore so creature ground probes see through it.
    /// </summary>
    public class ZooBuilder
    {
        public readonly Transform root;
        public readonly float sx;               // +1, or -1 if the root's x axis came out mirrored relative to "right"
        public readonly List<Collider> colliders = new List<Collider>();

        public ZooBuilder(Transform root, float sx) { this.root = root; this.sx = sx; }

        public Vector3 P(float x, float y, float z) { return new Vector3(x * sx, y, z); }
        public Vector3 P(Vector3 v) { return new Vector3(v.x * sx, v.y, v.z); }

        public GameObject Group(string name, Transform parent = null)
        {
            var g = new GameObject(name);
            g.transform.SetParent(parent ?? root, false);
            return g;
        }

        void Register(GameObject g, bool collide, bool floor)
        {
            Collider c = g.GetComponent<Collider>();
            if (c == null) return;
            if (!collide) { UnityEngine.Object.Destroy(c); return; }
            g.layer = 15;
            colliders.Add(c);
            if (!floor) Geo.ProbeIgnore.Add(c);
        }

        /// <summary>Axis-aligned box: centre (x, y, z) in the site frame, size (w along x, h, l along z).</summary>
        public GameObject Box(Transform parent, string name, float x, float y, float z, float w, float h, float l, Material m, bool collide = false, bool floor = false, float yawDeg = 0f)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Cube);
            g.name = name;
            g.transform.SetParent(parent ?? root, false);
            g.transform.localPosition = P(x, y, z);
            g.transform.localRotation = Quaternion.Euler(0f, yawDeg * sx, 0f);
            g.transform.localScale = new Vector3(w, h, l);
            g.GetComponent<Renderer>().sharedMaterial = m;
            Register(g, collide, floor);
            return g;
        }

        public GameObject Cylinder(Transform parent, string name, float x, float y0, float z, float diameter, float height, Material m, bool collide = false)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            g.name = name;
            g.transform.SetParent(parent ?? root, false);
            g.transform.localPosition = P(x, y0 + height * 0.5f, z);
            g.transform.localScale = new Vector3(diameter, height * 0.5f, diameter);
            g.GetComponent<Renderer>().sharedMaterial = m;
            Register(g, collide, false);
            return g;
        }

        public GameObject Sphere(Transform parent, string name, Vector3 c, float d, Material m)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            g.name = name;
            g.transform.SetParent(parent ?? root, false);
            g.transform.localPosition = P(c);
            g.transform.localScale = Vector3.one * d;
            g.GetComponent<Renderer>().sharedMaterial = m;
            Register(g, false, false);
            return g;
        }

        /// <summary>A square-section bar from a to b (site frame).</summary>
        public GameObject Beam(Transform parent, string name, Vector3 a, Vector3 b, float t, Material m, bool collide = false)
        {
            Vector3 pa = P(a), pb = P(b), d = pb - pa;
            float len = d.magnitude;
            if (len < 1e-3f) return null;
            var g = GameObject.CreatePrimitive(PrimitiveType.Cube);
            g.name = name;
            g.transform.SetParent(parent ?? root, false);
            g.transform.localPosition = (pa + pb) * 0.5f;
            g.transform.localRotation = Quaternion.LookRotation(d / len, Mathf.Abs(Vector3.Dot(d / len, Vector3.up)) > 0.95f ? Vector3.forward : Vector3.up);
            g.transform.localScale = new Vector3(t, t, len);
            g.GetComponent<Renderer>().sharedMaterial = m;
            Register(g, collide, false);
            return g;
        }

        public GameObject MeshObject(Transform parent, string name, Mesh mesh, Material m, bool collide = false, bool floor = false)
        {
            var g = new GameObject(name);
            g.transform.SetParent(parent ?? root, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            g.AddComponent<MeshRenderer>().sharedMaterial = m;
            if (collide)
            {
                var mc = g.AddComponent<MeshCollider>();
                mc.convex = false;
                mc.sharedMesh = mesh;
                g.layer = 15;
                colliders.Add(mc);
                if (!floor) Geo.ProbeIgnore.Add(mc);
            }
            return g;
        }

        // ------------------------------------------------------------------ composite pieces

        /// <summary>Posts and two rails round a rectangle or circle.</summary>
        public void Fence(Transform parent, ZooEnclosureDef e, float height, float spacing, Material post, Material rail, bool collide)
        {
            var pts = Outline(e, spacing);
            for (int i = 0; i < pts.Count; i++)
            {
                Vector3 a = pts[i], b = pts[(i + 1) % pts.Count];
                Cylinder(parent, "post", a.x, e.floor, a.z, 0.18f, height, post, collide);
                Beam(parent, "rail", new Vector3(a.x, e.floor + height * 0.45f, a.z), new Vector3(b.x, e.floor + height * 0.45f, b.z), 0.1f, rail, collide);
                Beam(parent, "rail", new Vector3(a.x, e.floor + height * 0.92f, a.z), new Vector3(b.x, e.floor + height * 0.92f, b.z), 0.1f, rail, false);
            }
        }

        /// <summary>Vertical bars round the outline, a top ring and a roof grid.</summary>
        public void Cage(Transform parent, ZooEnclosureDef e, float barSpacing, Material bars, bool roof)
        {
            var pts = Outline(e, barSpacing);
            float top = e.floor + e.height;
            for (int i = 0; i < pts.Count; i++)
            {
                Vector3 a = pts[i], b = pts[(i + 1) % pts.Count];
                Cylinder(parent, "bar", a.x, e.floor, a.z, 0.12f, e.height, bars, true);
                Beam(parent, "topRail", new Vector3(a.x, top, a.z), new Vector3(b.x, top, b.z), 0.18f, bars);
                Beam(parent, "midRail", new Vector3(a.x, e.floor + 0.3f, a.z), new Vector3(b.x, e.floor + 0.3f, b.z), 0.14f, bars);
            }
            if (!roof || e.Circular) return;
            for (float x = -e.width * 0.5f; x <= e.width * 0.5f + 0.01f; x += barSpacing * 2.5f)
                Beam(parent, "roofBar", new Vector3(e.x + x, top, e.z - e.length * 0.5f), new Vector3(e.x + x, top, e.z + e.length * 0.5f), 0.1f, bars);
        }

        /// <summary>Points round an enclosure's outline, about `spacing` metres apart.</summary>
        public static List<Vector3> Outline(ZooEnclosureDef e, float spacing)
        {
            var pts = new List<Vector3>();
            if (e.Wedge)
            {
                float a0 = (e.angle - e.span * 0.5f) * Mathf.Deg2Rad, a1 = (e.angle + e.span * 0.5f) * Mathf.Deg2Rad;
                int no = Mathf.Max(3, Mathf.RoundToInt((a1 - a0) * e.outerRadius / spacing)), ni = Mathf.Max(2, Mathf.RoundToInt((a1 - a0) * e.innerRadius / spacing));
                int nr = Mathf.Max(1, Mathf.RoundToInt((e.outerRadius - e.innerRadius) / spacing));
                for (int i = 0; i < nr; i++) { float r = Mathf.Lerp(e.innerRadius, e.outerRadius, i / (float)nr); pts.Add(new Vector3(e.hubX + Mathf.Sin(a0) * r, 0f, e.hubZ + Mathf.Cos(a0) * r)); }
                for (int i = 0; i < no; i++) { float a = Mathf.Lerp(a0, a1, i / (float)no); pts.Add(new Vector3(e.hubX + Mathf.Sin(a) * e.outerRadius, 0f, e.hubZ + Mathf.Cos(a) * e.outerRadius)); }
                for (int i = 0; i < nr; i++) { float r = Mathf.Lerp(e.outerRadius, e.innerRadius, i / (float)nr); pts.Add(new Vector3(e.hubX + Mathf.Sin(a1) * r, 0f, e.hubZ + Mathf.Cos(a1) * r)); }
                for (int i = 0; i < ni; i++) { float a = Mathf.Lerp(a1, a0, i / (float)ni); pts.Add(new Vector3(e.hubX + Mathf.Sin(a) * e.innerRadius, 0f, e.hubZ + Mathf.Cos(a) * e.innerRadius)); }
                return pts;
            }
            if (e.Circular)
            {
                int n = Mathf.Max(8, Mathf.RoundToInt(2f * Mathf.PI * e.radius / spacing));
                for (int i = 0; i < n; i++) { float a = i * 2f * Mathf.PI / n; pts.Add(new Vector3(e.x + Mathf.Sin(a) * e.radius, 0f, e.z + Mathf.Cos(a) * e.radius)); }
                return pts;
            }
            float hw = e.width * 0.5f, hl = e.length * 0.5f;
            Vector3[] c = { new Vector3(-hw, 0, -hl), new Vector3(hw, 0, -hl), new Vector3(hw, 0, hl), new Vector3(-hw, 0, hl) };
            for (int s = 0; s < 4; s++)
            {
                Vector3 a = c[s], b = c[(s + 1) % 4];
                int n = Mathf.Max(1, Mathf.RoundToInt((b - a).magnitude / spacing));
                for (int i = 0; i < n; i++) { Vector3 p = Vector3.Lerp(a, b, i / (float)n); pts.Add(new Vector3(e.x + p.x, 0f, e.z + p.z)); }
            }
            return pts;
        }

        /// <summary>
        /// A mesh seen from both sides. Each side gets its own copy of the vertices: front and back faces sharing
        /// vertices average their normals to zero, and a lit (or translucent) shader then draws them black.
        /// </summary>
        public static Mesh TwoSided(string name, List<Vector3> v, List<int> tri, List<Vector2> uv = null)
        {
            int n = v.Count;
            var v2 = new List<Vector3>(n * 2); v2.AddRange(v); v2.AddRange(v);
            var t2 = new List<int>(tri.Count * 2); t2.AddRange(tri);
            for (int i = 0; i + 2 < tri.Count; i += 3) { t2.Add(tri[i] + n); t2.Add(tri[i + 2] + n); t2.Add(tri[i + 1] + n); }
            var m = new Mesh { name = name };
            if (v2.Count > 65000) m.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            m.SetVertices(v2); m.SetTriangles(t2, 0);
            if (uv != null && uv.Count == n) { var u2 = new List<Vector2>(uv); u2.AddRange(uv); m.SetUVs(0, u2); }
            m.RecalculateNormals(); m.RecalculateBounds();
            return m;
        }

        /// <summary>A one-sided mesh whose every triangle is turned to face up (+y), whatever the site frame's handedness.</summary>
        public static Mesh UpFacing(string name, List<Vector3> v, List<int> tri, List<Vector2> uv)
        {
            for (int i = 0; i + 2 < tri.Count; i += 3)
            {
                Vector3 a = v[tri[i]], b = v[tri[i + 1]], c = v[tri[i + 2]];
                if (Vector3.Cross(b - a, c - a).y < 0f) { int k = tri[i + 1]; tri[i + 1] = tri[i + 2]; tri[i + 2] = k; }
            }
            var m = new Mesh { name = name };
            if (v.Count > 65000) m.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            m.SetVertices(v); m.SetTriangles(tri, 0);
            if (uv != null) m.SetUVs(0, uv);
            m.RecalculateNormals(); m.RecalculateBounds();
            return m;
        }

        /// <summary>A flat annular sector (wedge ground, ring paths), double sided, at height y.</summary>
        public Mesh SectorMesh(float hx, float hz, float r0, float r1, float a0Deg, float a1Deg, float y)
        {
            var v = new List<Vector3>(); var tri = new List<int>();
            int seg = Mathf.Max(2, Mathf.CeilToInt(Mathf.Abs(a1Deg - a0Deg) / 4f));
            for (int i = 0; i <= seg; i++)
            {
                float a = Mathf.Lerp(a0Deg, a1Deg, i / (float)seg) * Mathf.Deg2Rad;
                v.Add(P(hx + Mathf.Sin(a) * r0, y, hz + Mathf.Cos(a) * r0));
                v.Add(P(hx + Mathf.Sin(a) * r1, y, hz + Mathf.Cos(a) * r1));
            }
            for (int i = 0; i < seg; i++)
            {
                int a = i * 2, b = a + 1, c = a + 2, d = a + 3;
                tri.AddRange(new[] { a, b, c, b, d, c });
            }
            return TwoSided("zooSector", v, tri);
        }

        /// <summary>Ground patch matching an enclosure's footprint.</summary>
        public void Ground(Transform parent, ZooEnclosureDef e, Material m, float y, float thick = 0.08f)
        {
            if (e.Wedge) MeshObject(parent, "ground", SectorMesh(e.hubX, e.hubZ, e.innerRadius, e.outerRadius, e.angle - e.span * 0.5f, e.angle + e.span * 0.5f, y + thick), m);
            else if (e.Circular) Cylinder(parent, "ground", e.x, y, e.z, e.radius * 2f, thick, m);
            else Box(parent, "ground", e.x, y + thick * 0.5f, e.z, e.width, thick, e.length, m);
        }

        /// <summary>Lattice dome (meridians + parallels) with a translucent skin. r = radius, h = height.</summary>
        public void Dome(Transform parent, float cx, float y0, float cz, float r, float h, Material frame, Material skin, int meridians = 16, int parallels = 5)
        {
            for (int i = 0; i < meridians; i++)
            {
                float a = i * 2f * Mathf.PI / meridians;
                Vector3 prev = Vector3.zero;
                for (int j = 0; j <= 8; j++)
                {
                    float t = j / 8f * Mathf.PI * 0.5f;
                    var p = new Vector3(cx + Mathf.Sin(a) * Mathf.Cos(t) * r, y0 + Mathf.Sin(t) * h, cz + Mathf.Cos(a) * Mathf.Cos(t) * r);
                    if (j > 0) Beam(parent, "rib", prev, p, 0.16f, frame);
                    prev = p;
                }
            }
            for (int j = 1; j <= parallels; j++)
            {
                float t = j / (parallels + 1f) * Mathf.PI * 0.5f;
                float rr = Mathf.Cos(t) * r, yy = y0 + Mathf.Sin(t) * h;
                int n = meridians * 2;
                for (int i = 0; i < n; i++)
                {
                    float a0 = i * 2f * Mathf.PI / n, a1 = (i + 1) * 2f * Mathf.PI / n;
                    Beam(parent, "ring", new Vector3(cx + Mathf.Sin(a0) * rr, yy, cz + Mathf.Cos(a0) * rr), new Vector3(cx + Mathf.Sin(a1) * rr, yy, cz + Mathf.Cos(a1) * rr), 0.12f, frame);
                }
            }
            MeshObject(parent, "skin", HemisphereMesh(cx, y0, cz, r, h, 24, 10), skin);
        }

        Mesh HemisphereMesh(float cx, float y0, float cz, float r, float h, int seg, int rings)
        {
            var v = new List<Vector3>(); var tri = new List<int>();
            for (int j = 0; j <= rings; j++)
            {
                float t = j / (float)rings * Mathf.PI * 0.5f;
                for (int i = 0; i <= seg; i++)
                {
                    float a = i * 2f * Mathf.PI / seg;
                    v.Add(P(cx + Mathf.Sin(a) * Mathf.Cos(t) * r, y0 + Mathf.Sin(t) * h, cz + Mathf.Cos(a) * Mathf.Cos(t) * r));
                }
            }
            for (int j = 0; j < rings; j++)
                for (int i = 0; i < seg; i++)
                {
                    int a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1;
                    tri.AddRange(new[] { a, c, b, b, c, d });
                }
            return TwoSided("zooDome", v, tri);   // inside faces too
        }

        /// <summary>Vertical open cylinder wall (nets, tanks of round shape). Double sided.</summary>
        public Mesh WallRing(float cx, float cz, float r, float y0, float y1, int seg)
        {
            var v = new List<Vector3>(); var tri = new List<int>();
            for (int i = 0; i <= seg; i++)
            {
                float a = i * 2f * Mathf.PI / seg;
                v.Add(P(cx + Mathf.Sin(a) * r, y0, cz + Mathf.Cos(a) * r));
                v.Add(P(cx + Mathf.Sin(a) * r, y1, cz + Mathf.Cos(a) * r));
            }
            for (int i = 0; i < seg; i++)
            {
                int a = i * 2, b = a + 1, c = a + 2, d = a + 3;
                tri.AddRange(new[] { a, b, c, b, d, c });
            }
            return TwoSided("zooWallRing", v, tri);
        }

        /// <summary>
        /// A glass tube along a polyline (site frame). Returns the render mesh (double sided). `holeNear`/`holeDir`:
        /// faces of the tube near that point whose outward normal points along holeDir are left out (a junction).
        /// </summary>
        public Mesh TubeMesh(IList<Vector3> path, float radius, int sides, bool closedLoop, Vector3? holeNear = null, Vector3 holeDir = default(Vector3), float holeRadius = 0f)
        {
            var v = new List<Vector3>(); var tri = new List<int>();
            int n = path.Count;
            var nrm = new List<Vector3>();
            for (int i = 0; i < n; i++)
            {
                Vector3 prev = path[closedLoop ? (i - 1 + n) % n : Mathf.Max(0, i - 1)];
                Vector3 next = path[closedLoop ? (i + 1) % n : Mathf.Min(n - 1, i + 1)];
                Vector3 t = (next - prev).normalized;
                Vector3 side = Vector3.Cross(Vector3.up, t).normalized;
                if (side.sqrMagnitude < 0.5f) side = Vector3.right;
                Vector3 up = Vector3.Cross(t, side).normalized;
                for (int s = 0; s < sides; s++)
                {
                    float a = s * 2f * Mathf.PI / sides;
                    Vector3 dir = side * Mathf.Cos(a) + up * Mathf.Sin(a);
                    v.Add(P(path[i] + dir * radius));
                    nrm.Add(dir);
                }
            }
            int segs = closedLoop ? n : n - 1;
            for (int i = 0; i < segs; i++)
            {
                int i1 = (i + 1) % n;
                for (int s = 0; s < sides; s++)
                {
                    int s1 = (s + 1) % sides;
                    int a = i * sides + s, b = i * sides + s1, c = i1 * sides + s, d = i1 * sides + s1;
                    if (holeNear.HasValue)
                    {
                        Vector3 mid = (path[i] + path[i1]) * 0.5f;
                        Vector3 nAvg = (nrm[a] + nrm[d]).normalized;
                        if ((mid - holeNear.Value).magnitude < holeRadius && Vector3.Dot(nAvg, holeDir) > 0.15f) continue;
                    }
                    tri.AddRange(new[] { a, c, b, b, c, d });
                }
            }
            return TwoSided("zooTube", v, tri);
        }

        /// <summary>Walkway planks inside a tube: one collider box per path segment, top at centre - radius*0.62.</summary>
        public void TubeFloor(Transform parent, IList<Vector3> path, float radius, bool closedLoop, Material m)
        {
            int n = path.Count, segs = closedLoop ? n : n - 1;
            float drop = radius * 0.62f, w = radius * 1.4f;
            for (int i = 0; i < segs; i++)
            {
                Vector3 a = path[i] - Vector3.up * (drop + 0.15f), b = path[(i + 1) % n] - Vector3.up * (drop + 0.15f);
                Vector3 pa = P(a), pb = P(b), d = pb - pa;
                float len = d.magnitude; if (len < 0.01f) continue;
                var g = GameObject.CreatePrimitive(PrimitiveType.Cube);
                g.name = "walkway";
                g.transform.SetParent(parent ?? root, false);
                g.transform.localPosition = (pa + pb) * 0.5f;
                g.transform.localRotation = Quaternion.LookRotation(d / len, Vector3.up);
                g.transform.localScale = new Vector3(w, 0.3f, len + 0.6f);   // overlap so there are no seams to trip on
                g.GetComponent<Renderer>().sharedMaterial = m;
                Register(g, true, false);
            }
        }

        /// <summary>A sign on a post: portrait (or blank) plus a text label, facing -z (toward the path in front).</summary>
        public void Placard(Transform parent, float x, float z, float faceYaw, Texture2D picture, string text, Material board)
        {
            var g = Group("placard", parent);
            g.transform.localPosition = P(x, 0f, z);
            g.transform.localRotation = Quaternion.Euler(0f, faceYaw * sx, 0f);
            var post = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            post.transform.SetParent(g.transform, false);
            post.transform.localPosition = new Vector3(0f, 0.8f, 0f); post.transform.localScale = new Vector3(0.12f, 0.8f, 0.12f);
            post.GetComponent<Renderer>().sharedMaterial = ZooMat.Solid(ZooMat.Steel);
            UnityEngine.Object.Destroy(post.GetComponent<Collider>());
            var bd = GameObject.CreatePrimitive(PrimitiveType.Cube);
            bd.transform.SetParent(g.transform, false);
            bd.transform.localPosition = new Vector3(0f, 1.9f, 0f); bd.transform.localScale = new Vector3(1.6f, 1.1f, 0.08f);
            bd.GetComponent<Renderer>().sharedMaterial = board;
            UnityEngine.Object.Destroy(bd.GetComponent<Collider>());
            var pic = GameObject.CreatePrimitive(PrimitiveType.Quad);
            pic.name = "portrait";
            pic.transform.SetParent(g.transform, false);
            pic.transform.localPosition = new Vector3(0f, 2.05f, -0.05f); pic.transform.localScale = new Vector3(0.75f, 0.75f, 1f);
            pic.GetComponent<Renderer>().sharedMaterial = ZooMat.Picture(picture);
            UnityEngine.Object.Destroy(pic.GetComponent<Collider>());
            try
            {
                var tg = new GameObject("label");
                tg.transform.SetParent(g.transform, false);
                tg.transform.localPosition = new Vector3(0f, 1.52f, -0.06f);
                var tm = tg.AddComponent<TextMesh>();
                Font f = Resources.GetBuiltinResource<Font>("Arial.ttf");
                if (f != null) { tm.font = f; tg.GetComponent<MeshRenderer>().sharedMaterial = f.material; }
                tm.text = text; tm.anchor = TextAnchor.MiddleCenter; tm.alignment = TextAlignment.Center;
                tm.characterSize = 0.045f; tm.fontSize = 48; tm.color = Color.white;
            }
            catch (Exception ex) { XenoLog.Dbg("Zoo placard text: " + ex.Message); }
        }

        /// <summary>A lamp post. Returns the lamp head so the facility can switch it on (filled) and off (empty).</summary>
        public Renderer Lamp(Transform parent, float x, float z, float h, bool on)
        {
            Cylinder(parent, "lampPost", x, 0f, z, 0.14f, h, ZooMat.Solid(ZooMat.Dark));
            var head = Sphere(parent, "lamp", new Vector3(x, h + 0.2f, z), 0.5f, on ? ZooMat.Glow(ZooMat.Lamp) : ZooMat.Solid(ZooMat.LampOff));
            return head.GetComponent<Renderer>();
        }
    }
}
