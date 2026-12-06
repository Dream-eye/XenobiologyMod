using System;
using System.Collections.Generic;
using System.Linq;

namespace Xenobiology
{
    /// <summary>Per-kerbal xenobiology service record (Final Frontier does not store custom counters).</summary>
    public class KerbalXenoRecord
    {
        public string name;
        public readonly HashSet<string> species = new HashSet<string>();     // species this kerbal has personally observed
        public readonly HashSet<string> captured = new HashSet<string>();    // species caught live
        public readonly HashSet<string> lairs = new HashSet<string>();       // lairs surveyed
        public int captures, analyses, fossils, clades, panspermia, zooDays;

        public int Count(XenoAchievement kind, string body)
        {
            switch (kind)
            {
                case XenoAchievement.Discover: return string.IsNullOrEmpty(body) ? species.Count : species.Count(s => OnBody(s, body));
                case XenoAchievement.Capture: return captures;
                case XenoAchievement.Analyse: return analyses;
                case XenoAchievement.Fossil: return fossils;
                case XenoAchievement.Clade: return clades;
                case XenoAchievement.Panspermia: return panspermia;
                case XenoAchievement.LairSurvey: return lairs.Count;
                case XenoAchievement.ZooKeeping: return zooDays;
            }
            return 0;
        }

        public bool Has(XenoAchievement kind, string subject)
        {
            switch (kind)
            {
                case XenoAchievement.Discover: return species.Contains(subject);
                case XenoAchievement.Capture: return captured.Contains(subject);
                case XenoAchievement.LairSurvey: return lairs.Contains(subject);
            }
            return false;
        }

        static bool OnBody(string species, string body)
        {
            LifeformDef l;
            return XenoDatabase.Lifeforms.TryGetValue(species, out l) && string.Equals(l.body, body, StringComparison.OrdinalIgnoreCase);
        }

        public void Load(ConfigNode n)
        {
            foreach (string s in n.GetValues("species")) species.Add(s);
            foreach (string s in n.GetValues("captured")) captured.Add(s);
            foreach (string s in n.GetValues("lair")) lairs.Add(s);
            n.TryGetValue("captures", ref captures); n.TryGetValue("analyses", ref analyses); n.TryGetValue("fossils", ref fossils);
            n.TryGetValue("clades", ref clades); n.TryGetValue("panspermia", ref panspermia); n.TryGetValue("zooDays", ref zooDays);
        }

        public void Save(ConfigNode n)
        {
            n.AddValue("name", name);
            foreach (string s in species) n.AddValue("species", s);
            foreach (string s in captured) n.AddValue("captured", s);
            foreach (string s in lairs) n.AddValue("lair", s);
            n.AddValue("captures", captures); n.AddValue("analyses", analyses); n.AddValue("fossils", fossils);
            n.AddValue("clades", clades); n.AddValue("panspermia", panspermia);
            if (zooDays > 0) n.AddValue("zooDays", zooDays);
        }
    }

    public partial class XenoScenario
    {
        public readonly Dictionary<string, KerbalXenoRecord> Records = new Dictionary<string, KerbalXenoRecord>();
        readonly HashSet<string> worldFirsts = new HashSet<string>();   // achievement kinds already done once in this save
        // kerbals behind the record call that triggered the current Recompute (credited for clades / panspermia it reveals)
        readonly List<ProtoCrewMember> lastActors = new List<ProtoCrewMember>();

        public KerbalXenoRecord RecordFor(string kerbal)
        {
            if (string.IsNullOrEmpty(kerbal)) return null;
            KerbalXenoRecord r;
            if (!Records.TryGetValue(kerbal, out r)) Records[kerbal] = r = new KerbalXenoRecord { name = kerbal };
            return r;
        }

        public bool WorldFirstDone(XenoAchievement kind) { return worldFirsts.Contains(kind.ToString()); }

        // ------------------------------------------------------------------ crediting

        static ProtoCrewMember Roster(string name)
        {
            if (string.IsNullOrEmpty(name) || HighLogic.CurrentGame == null || HighLogic.CurrentGame.CrewRoster == null) return null;
            try { return HighLogic.CurrentGame.CrewRoster[name]; } catch { return null; }
        }

        /// <summary>
        /// Who gets the credit: an explicit crew list if the caller has one (a vessel's sensors credit every crew
        /// member aboard), otherwise the kerbal named as observer, otherwise the crew of the active vessel.
        /// </summary>
        static List<ProtoCrewMember> ResolveCrew(string observer, IEnumerable<ProtoCrewMember> crew)
        {
            var list = new List<ProtoCrewMember>();
            if (crew != null) foreach (var k in crew) if (k != null && !list.Contains(k)) list.Add(k);
            if (list.Count > 0) return list;
            ProtoCrewMember p = Roster(observer);
            if (p != null) { list.Add(p); return list; }
            if (HighLogic.LoadedSceneIsFlight && FlightGlobals.ActiveVessel != null)
                foreach (var k in FlightGlobals.ActiveVessel.GetVesselCrew()) if (k != null) list.Add(k);
            return list;
        }

        void SetActors(List<ProtoCrewMember> crew) { lastActors.Clear(); lastActors.AddRange(crew); }

        XenoAchievementEvent NewEvent(XenoAchievement kind, string subject, string body, List<ProtoCrewMember> crew)
        {
            var e = new XenoAchievementEvent { kind = kind, subject = subject ?? "", body = body ?? "" };
            e.crew.AddRange(crew);
            // a world first needs someone to credit: a probe or a background poll doesn't use it up
            e.firstEver = crew.Count > 0 && worldFirsts.Add(kind.ToString());
            return e;
        }

        // ------------------------------------------------------------------ hooks called from the record API

        void OnObserved(LifeformDef l, bool isNew, string observer, IEnumerable<ProtoCrewMember> crewIn)
        {
            var crew = ResolveCrew(observer, crewIn);
            SetActors(crew);
            bool anyNewToKerbal = isNew;
            foreach (var k in crew) if (RecordFor(k.name).species.Add(l.name)) anyNewToKerbal = true;
            if (!anyNewToKerbal) return;   // a repeat sighting: nothing to celebrate
            var e = NewEvent(XenoAchievement.Discover, l.name, l.body, crew);
            e.newToSave = isNew;
            pendingEvents.Add(e);
        }

        /// <summary>A live specimen was put into a CO-Z unit.</summary>
        public void RecordCapture(LifeformDef l, string catcher)
        {
            if (l == null) return;
            var crew = ResolveCrew(catcher, null);
            bool newToSave = !Records.Values.Any(r => r.captured.Contains(l.name));
            foreach (var k in crew) { var r = RecordFor(k.name); r.captures++; r.captured.Add(l.name); }
            var e = NewEvent(XenoAchievement.Capture, l.name, l.body, crew);
            e.newToSave = newToSave;
            XenoEvents.Fire(e);
        }

        void OnFossilStudied(FossilDef f, bool isNew, string scientist)
        {
            var crew = ResolveCrew(scientist, null);
            SetActors(crew);
            foreach (var k in crew) RecordFor(k.name).fossils++;
            var e = NewEvent(XenoAchievement.Fossil, f.name, f.body, crew);
            e.newToSave = isNew;
            pendingEvents.Add(e);
        }

        void OnAnalysed(string key, IEnumerable<ProtoCrewMember> scientists)
        {
            var crew = ResolveCrew(null, scientists);
            SetActors(crew);
            foreach (var k in crew) RecordFor(k.name).analyses++;
            string body = "";
            if (key.StartsWith("species:")) { LifeformDef l; if (XenoDatabase.Lifeforms.TryGetValue(key.Substring(8), out l)) body = l.body; }
            else if (key.StartsWith("fossil:")) { FossilDef f; if (XenoDatabase.Fossils.TryGetValue(key.Substring(7), out f)) body = f.body; }
            var e = NewEvent(XenoAchievement.Analyse, key, body, crew);
            e.newToSave = true;
            pendingEvents.Add(e);
        }

        /// <summary>A Xenozoo keeper has now served `days` whole days (ribbons count these).</summary>
        public void RecordZooService(ProtoCrewMember k, int days)
        {
            if (k == null) return;
            var r = RecordFor(k.name);
            if (days <= r.zooDays) return;
            r.zooDays = days;
            var e = NewEvent(XenoAchievement.ZooKeeping, "Xenozoo", FlightGlobals.GetHomeBodyName(), new List<ProtoCrewMember> { k });
            e.newToSave = true;
            XenoEvents.Fire(e);
        }

        /// <summary>A kerbal surveyed the inside of a lair for the first time in this save.</summary>
        public void RecordLairSurvey(LairDef d, string who)
        {
            if (d == null) return;
            var crew = ResolveCrew(who, null);
            foreach (var k in crew) RecordFor(k.name).lairs.Add(d.name);
            var e = NewEvent(XenoAchievement.LairSurvey, d.name, d.body, crew);
            e.newToSave = true;
            XenoEvents.Fire(e);
        }

        void OnRevealed(XenoAchievement kind, string subject, string body)
        {
            foreach (var k in lastActors)
            {
                var r = RecordFor(k.name);
                if (kind == XenoAchievement.Clade) r.clades++; else r.panspermia++;
            }
            var e = NewEvent(kind, subject, body, lastActors);
            e.newToSave = true;
            pendingEvents.Add(e);
        }

        // events queued during a record call fire after Recompute, so listeners see the finished state
        readonly List<XenoAchievementEvent> pendingEvents = new List<XenoAchievementEvent>();

        void FlushEvents()
        {
            lastActors.Clear();
            if (pendingEvents.Count == 0) return;
            var list = pendingEvents.ToArray();
            pendingEvents.Clear();
            foreach (var e in list) XenoEvents.Fire(e);
        }

        // ------------------------------------------------------------------ persistence

        void LoadRecords(ConfigNode node)
        {
            Records.Clear(); worldFirsts.Clear(); lastActors.Clear(); pendingEvents.Clear();
            ConfigNode rn = node.GetNode("XENO_RECORDS");
            if (rn == null) { BackfillRecords(); return; }
            foreach (string s in rn.GetValues("first")) worldFirsts.Add(s);
            foreach (ConfigNode n in rn.GetNodes("KERBAL"))
            {
                string name = n.GetValue("name");
                if (string.IsNullOrEmpty(name)) continue;
                RecordFor(name).Load(n);
            }
        }

        void SaveRecords(ConfigNode node)
        {
            ConfigNode rn = node.AddNode("XENO_RECORDS");
            foreach (string s in worldFirsts) rn.AddValue("first", s);
            foreach (var r in Records.Values) r.Save(rn.AddNode("KERBAL"));
        }

        /// <summary>
        /// Saves made before the records existed: rebuild what the discovery log can tell us, and mark the world
        /// firsts that have plainly already happened so nobody is handed "First Contact" for their fortieth species.
        /// </summary>
        void BackfillRecords()
        {
            foreach (var s in Species.Values)
                if (Roster(s.discoveredBy) != null) RecordFor(s.discoveredBy).species.Add(s.id);
            foreach (var f in Fossils.Values)
                if (Roster(f.studiedBy) != null) RecordFor(f.studiedBy).fossils += Math.Max(1, f.studies);
            foreach (var l in Lairs.Values)
                if (Roster(l.surveyedBy) != null) RecordFor(l.surveyedBy).lairs.Add(l.id);
            if (Species.Count > 0) worldFirsts.Add(XenoAchievement.Discover.ToString());
            if (Fossils.Count > 0) worldFirsts.Add(XenoAchievement.Fossil.ToString());
            if (Analysed.Count > 0) worldFirsts.Add(XenoAchievement.Analyse.ToString());
            if (Analysed.Any(a => a.StartsWith("species:"))) worldFirsts.Add(XenoAchievement.Capture.ToString());
            if (Lairs.Values.Any(l => !string.IsNullOrEmpty(l.surveyedBy))) worldFirsts.Add(XenoAchievement.LairSurvey.ToString());
            if (announced.Any(a => a.StartsWith("clade:"))) worldFirsts.Add(XenoAchievement.Clade.ToString());
            if (announced.Any(a => a.StartsWith("pan:"))) worldFirsts.Add(XenoAchievement.Panspermia.ToString());
            if (Records.Count > 0) XenoLog.Info("Rebuilt xenobiology service records for " + Records.Count + " kerbal(s) from the discovery log");
        }
    }
}
