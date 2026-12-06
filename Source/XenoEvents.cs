using System;
using System.Collections.Generic;

namespace Xenobiology
{
    /// <summary>The kinds of xenobiology achievement other systems (Final Frontier ribbons, contracts) can react to.</summary>
    public enum XenoAchievement
    {
        Discover,     // a kerbal observed a species (subject = species name)
        Capture,      // a live specimen went into a CO-Z unit (subject = species name)
        Analyse,      // a lab analysis finished (subject = "species:x" / "fossil:x" / artifact key)
        Fossil,       // a fossil outcrop was studied (subject = fossil name)
        Clade,        // a clade was resolved in a tree of life (subject = clade name)
        Panspermia,   // a panspermia event was confirmed (subject = event name)
        LairSurvey,   // a lair's interior was surveyed (subject = lair name)
        ZooKeeping,   // another whole day of service as a Xenozoo keeper (counter = days served)
    }

    public class XenoAchievementEvent
    {
        public XenoAchievement kind;
        public string subject = "";
        public string body = "";
        /// <summary>True when this is the first achievement of this kind anywhere in the save (world first).</summary>
        public bool firstEver;
        /// <summary>True when the subject is new to the whole save (a brand-new species, fossil type, ...).</summary>
        public bool newToSave;
        /// <summary>Kerbals credited with it. May be empty (e.g. a probe or a MicrobiologyExpansion poll).</summary>
        public readonly List<ProtoCrewMember> crew = new List<ProtoCrewMember>();

        public override string ToString()
        {
            var names = new List<string>();
            foreach (var k in crew) if (k != null) names.Add(k.name);
            return kind + " '" + subject + "' on " + body + (firstEver ? " [world first]" : "") + (newToSave ? " [new]" : "") + " by " + (names.Count == 0 ? "nobody" : string.Join(", ", names.ToArray()));
        }
    }

    /// <summary>
    /// Core event bus. Fired by XenoScenario after its records are updated, so listeners can read
    /// XenoScenario.Instance.Records for up-to-date per-kerbal counters. Nothing in the core references
    /// Final Frontier or Contract Configurator; their bridges subscribe here.
    /// </summary>
    public static class XenoEvents
    {
        public static event Action<XenoAchievementEvent> OnAchievement;

        internal static void Fire(XenoAchievementEvent e)
        {
            XenoLog.Dbg("Achievement: " + e);
            if (OnAchievement == null) return;
            foreach (Action<XenoAchievementEvent> h in OnAchievement.GetInvocationList())
            {
                try { h(e); }
                catch (Exception ex) { XenoLog.Error("Achievement listener failed: " + ex); }
            }
        }
    }
}
