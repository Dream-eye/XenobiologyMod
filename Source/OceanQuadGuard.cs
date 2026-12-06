using System;
using System.Collections.Generic;
using UnityEngine;

namespace Xenobiology
{
    /// <summary>
    /// Works around stray squares of stock ocean on Scatterer worlds when BurstPQS is installed.
    ///
    /// Scatterer draws its own ocean and gets rid of the stock/Kopernicus ocean by adding a FakeOceanPQS mod to the
    /// ocean PQS, which calls PQS.DeactivateSphere() every 10 physics frames. BurstPQS builds ocean quads in background
    /// jobs; a job that finishes after the sphere was deactivated leaves its quad switched on, and because the sphere is
    /// inactive nothing ever hides it again. The result is flat, stock-coloured squares of every size lying on top of
    /// Scatterer's water (seen on Aveina, Kerbin can do the same).
    ///
    /// Fix: on any body whose ocean PQS carries Scatterer's FakeOceanPQS (so the stock ocean is meant to be invisible),
    /// turn off the renderers of any ocean quads that are visible. Does nothing without Scatterer, or when Scatterer's
    /// ocean is turned off (then there is no FakeOceanPQS and the stock ocean is the real ocean).
    /// </summary>
    [KSPAddon(KSPAddon.Startup.FlightAndKSC, false)]
    public class OceanQuadGuard : MonoBehaviour
    {
        static Type fakeOcean;
        static bool looked;
        float next;
        readonly List<PQ> stack = new List<PQ>(64);
        readonly HashSet<string> reported = new HashSet<string>();

        void Start()
        {
            if (!looked)
            {
                looked = true;
                foreach (var la in AssemblyLoader.loadedAssemblies)
                {
                    if (la.assembly == null) continue;
                    fakeOcean = la.assembly.GetType("Scatterer.FakeOceanPQS", false);
                    if (fakeOcean != null) break;
                }
            }
            if (fakeOcean == null) { Destroy(this); return; }
        }

        void Update()
        {
            if (Time.unscaledTime < next) return;
            next = Time.unscaledTime + 0.5f;
            CelestialBody b = HighLogic.LoadedSceneIsFlight ? FlightGlobals.currentMainBody : FlightGlobals.GetHomeBody();
            if (b == null || b.pqsController == null) return;
            try
            {
                PQS[] children = b.pqsController.ChildSpheres;
                if (children == null) return;
                foreach (PQS ocean in children)
                {
                    if (ocean == null || ocean.GetComponentInChildren(fakeOcean, true) == null) continue;
                    int n = HideQuads(ocean);
                    if (n > 0 && reported.Add(ocean.name))
                        XenoLog.Info("Ocean guard: hid " + n + " stray stock-ocean quad(s) on " + ocean.name +
                            " (Scatterer replaces this ocean; BurstPQS had left them switched on)");
                }
            }
            catch (Exception ex) { XenoLog.Info("Ocean guard: " + ex.Message); Destroy(this); }
        }

        int HideQuads(PQS ocean)
        {
            if (ocean.quads == null) return 0;
            int n = 0;
            stack.Clear();
            foreach (PQ q in ocean.quads) if (q != null) stack.Add(q);
            while (stack.Count > 0)
            {
                PQ q = stack[stack.Count - 1];
                stack.RemoveAt(stack.Count - 1);
                if (q == null) continue;
                if (q.meshRenderer != null && q.meshRenderer.enabled) { q.meshRenderer.enabled = false; n++; }
                if (q.subNodes != null) foreach (PQ s in q.subNodes) if (s != null) stack.Add(s);
            }
            return n;
        }
    }
}
