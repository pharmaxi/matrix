export default function SkeletonLoader() {
  return (
    <div className="max-w-2xl mx-auto space-y-4 animate-fadeIn">
      <div className="skeleton h-32 w-full rounded-lg" />
      <div className="grid grid-cols-2 gap-4">
        <div className="skeleton h-10 w-full rounded" />
        <div className="skeleton h-10 w-full rounded" />
      </div>
      <div className="skeleton h-12 w-full rounded-lg" />
      <div className="grid grid-cols-3 gap-3">
        {[1, 2, 3].map(i => (
          <div key={i} className="skeleton h-24 w-full rounded-lg" />
        ))}
      </div>
    </div>
  );
}
