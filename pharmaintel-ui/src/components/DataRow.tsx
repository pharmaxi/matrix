import MarkdownTableRenderer from "./MarkdownTableRenderer";

export default function DataRow({ label, value, highlight }: { label: string; value?: string; highlight?: boolean }) {
  if (!value) return null;
  if (value.includes("|") && value.includes("---") && value.includes("\n")) {
    return (
      <div className="data-row group">
        <span className="data-label">{label}</span>
        <MarkdownTableRenderer content={value} />
      </div>
    );
  }
  return (
    <div className="data-row group">
      <span className="data-label">{label}</span>
      <span className={`data-value ${highlight ? "text-primary font-medium" : ""}`}>
        {value}
      </span>
    </div>
  );
}
