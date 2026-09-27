import { type DrugMapping } from "../data/drugMappings";

export default function DrugChip({ drug }: { drug: DrugMapping | null }) {
  if (!drug) return null;
  return (
    <span className="inline-flex items-baseline gap-2">
      <span className="font-semibold text-foreground">{drug.nameZh}</span>
      <span className="text-sm text-muted-foreground">({drug.nameEn})</span>
    </span>
  );
}
