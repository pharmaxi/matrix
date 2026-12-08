import { memo } from "react";

const QualityScoreRing = memo(({ score }: { score: number }) => {
  const color = score >= 90 ? "#22c55e" : score >= 80 ? "#eab308" : "#ef4444";
  const circumference = 2 * Math.PI * 20;
  const offset = circumference - (score / 100) * circumference;
  const label = score >= 90 ? "优秀" : score >= 80 ? "良好" : "需改进";

  return (
    <div className="flex items-center gap-3">
      <div className="relative w-14 h-14">
        <svg viewBox="0 0 50 50" className="w-full h-full -rotate-90">
          <circle cx="25" cy="25" r="20" fill="none" stroke="hsl(var(--muted))" strokeWidth="4" />
          <circle cx="25" cy="25" r="20" fill="none" stroke={color} strokeWidth="4"
            strokeDasharray={circumference} strokeDashoffset={offset}
            strokeLinecap="round" style={{ transition: "stroke-dashoffset 0.8s ease-out" }} />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="text-xs font-bold" style={{ color }}>{score}</span>
        </div>
      </div>
      <div>
        <div className="text-sm font-bold text-foreground">{label}</div>
        <div className="text-xs text-muted-foreground">质量评分</div>
      </div>
    </div>
  );
});

export default QualityScoreRing;
