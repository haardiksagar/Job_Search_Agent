import type { SkillFrequency } from "../types/jobAgent";

interface SkillsChartProps {
  skills: SkillFrequency[];
}

export function SkillsChart({ skills }: SkillsChartProps) {
  return (
    <section className="card">
      <h3>Top Skills</h3>
      {skills.length === 0 ? (
        <p className="muted">No skills extracted from these listings.</p>
      ) : (
        <div className="skills-list">
          {skills.map((item) => (
            <div key={item.skill} className="skill-row">
              <div className="skill-meta">
                <span>{item.skill}</span>
                <span className="muted">
                  {item.count} ({item.percentage.toFixed(1)}%)
                </span>
              </div>
              <div className="skill-bar-track">
                <div
                  className="skill-bar-fill"
                  style={{ width: `${Math.min(item.percentage, 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
