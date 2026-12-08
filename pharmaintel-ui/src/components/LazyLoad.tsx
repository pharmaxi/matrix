import { Suspense, lazy } from 'react';

interface LazyWrapperProps {
  children: React.ReactNode;
  fallback?: React.ReactNode;
}

export function LazyWrapper({ children, fallback }: LazyWrapperProps) {
  const defaultFallback = (
    <div className="flex items-center justify-center min-h-[200px]">
      <div className="animate-spin w-6 h-6 border-2 border-primary border-t-transparent rounded-full" />
    </div>
  );

  return (
    <Suspense fallback={fallback || defaultFallback}>
      {children}
    </Suspense>
  );
}

export const lazyImport = <T extends Record<string, unknown>, K extends keyof T>(
  importFn: () => Promise<T>,
  exportName: K
) => {
  return lazy(() => importFn().then(module => ({ default: module[exportName] as React.ComponentType })));
};
