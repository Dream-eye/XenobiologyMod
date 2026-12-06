using System;
using System.Linq;

namespace Xenobiology
{
    /// <summary>
    /// Xenozoo conditions for XENO_STORY contracts (XenoStory.cs):
    ///   zoo_species    distinct species on exhibit (count); body = homeworld, or "offworld" for anything not from the home planet
    ///   zoo_kept       animals of `lifeform` (young and adults) at the zoo; or, with no lifeform, animals from `body`
    ///   zoo_level      facility level reached (count = the level)
    ///   zoo_filled     occupied enclosures, of `kind` and/or among `enclosures` (ids)
    ///   zoo_research   species studied to research `tier` or beyond (or `lifeform` alone)
    ///   zoo_born       animals born at the zoo
    ///   zoo_shows      live feeding shows staged
    /// </summary>
    public static class ZooStory
    {
        static bool FromBody(LifeformDef d, string body)
        {
            if (string.IsNullOrEmpty(body)) return true;
            var home = FlightGlobals.GetHomeBody();
            if (string.Equals(body, "offworld", StringComparison.OrdinalIgnoreCase)) return d.celestialBody != null && d.celestialBody != home;
            return string.Equals(d.body, body, StringComparison.OrdinalIgnoreCase) || (d.celestialBody != null && d.celestialBody.name == body);
        }

        public static int Progress(StoryCondition c)
        {
            var z = ZooScenario.Instance;
            if (z == null) return 0;
            var shown = z.Residents.Where(r => !r.InQuarantine && r.Def != null).ToList();
            switch (c.type)
            {
                case "zoo_species":
                    return shown.Select(r => r.Def.adultDef ?? r.Def).Where(d => FromBody(d, c.body)).Distinct().Count();
                case "zoo_kept":
                    if (!string.IsNullOrEmpty(c.lifeform)) return z.Residents.Count(r => r.Def != null && (r.species == c.lifeform || (r.Def.adultDef != null && r.Def.adultDef.name == c.lifeform)));
                    return z.Residents.Count(r => r.Def != null && FromBody(r.Def.adultDef ?? r.Def, c.body));
                case "zoo_level":
                    return z.Level >= c.count ? c.count : z.Level;
                case "zoo_filled":
                {
                    int n = 0;
                    foreach (var e in ZooDefs.Facility.enclosures)
                    {
                        if (!string.IsNullOrEmpty(c.kind) && !string.Equals(e.kind.ToString(), c.kind, StringComparison.OrdinalIgnoreCase)) continue;
                        if (c.enclosures.Length > 0 && !c.enclosures.Contains(e.id)) continue;
                        if (z.In(e.id).Any()) n++;
                    }
                    return n;
                }
                case "zoo_research":
                    if (!string.IsNullOrEmpty(c.lifeform))
                    {
                        LifeformDef l; return XenoDatabase.Lifeforms.TryGetValue(c.lifeform, out l) && ZooScenario.Tier(l) >= c.tier ? c.count : 0;
                    }
                    return z.Research.Count(kv => kv.Value >= c.tier);
                case "zoo_born":
                    return z.Born.Values.Sum();
                case "zoo_shows":
                    return z.feedingShows;
            }
            return 0;
        }

        /// <returns>a warning for a malformed condition, or null</returns>
        public static string Check(StoryCondition c)
        {
            ZooDefs.Ensure();
            if (!new[] { "zoo_species", "zoo_kept", "zoo_level", "zoo_filled", "zoo_research", "zoo_born", "zoo_shows" }.Contains(c.type)) return "unknown condition type '" + c.type + "'";
            if (!string.IsNullOrEmpty(c.lifeform) && !XenoDatabase.Lifeforms.ContainsKey(c.lifeform)) return "unknown lifeform '" + c.lifeform + "'";
            if (!string.IsNullOrEmpty(c.kind)) { try { Enum.Parse(typeof(ZooKind), c.kind, true); } catch { return "unknown enclosure kind '" + c.kind + "'"; } }
            foreach (var id in c.enclosures) if (ZooDefs.Facility.Enclosure(id) == null) return "unknown enclosure '" + id + "'";
            return null;
        }
    }
}
