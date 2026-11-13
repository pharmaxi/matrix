import { useState, useEffect } from "react";
import { fetchRecentTasks, type TaskInfo } from "../lib/api";

export default function StatusPage() {
  const [tasks, setTasks] = useState<TaskInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchTasks = async () => {
      try {
        const data = await fetchRecentTasks(20);
        setTasks(data);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : "加载失败");
      } finally {
        setLoading(false);
      }
    };
    fetchTasks();
    
    const interval = setInterval(fetchTasks, 5000);
    return () => clearInterval(interval);
  }, []);

  const formatDate = (dateStr: string | number) => {
    if (!dateStr) return "—";
    const date = new Date(typeof dateStr === "number" ? dateStr * 1000 : dateStr);
    if (Number.isNaN(date.getTime())) return "—";
    return date.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const statusConfig: Record<string, { label: string; className: string }> = {
    PENDING: { label: "等待中", className: "badge badge-default" },
    RUNNING: { label: "运行中", className: "badge badge-info" },
    DONE: { label: "已完成", className: "badge badge-success" },
    ERROR: { label: "失败", className: "badge badge-danger" },
    CANCELLED: { label: "已取消", className: "badge badge-default" },
  };

  return (
    <div className="max-w-4xl mx-auto animate-fadeIn">
      <div className="mb-6">
        <h2 className="text-xl font-bold text-foreground mb-1">查询历史</h2>
        <p className="text-sm text-muted-foreground">最近执行的查询任务</p>
      </div>

      {loading ? (
        <div className="card p-8 text-center">
          <div className="animate-spin w-6 h-6 border-2 border-primary border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">加载中...</p>
        </div>
      ) : error ? (
        <div className="card p-6 text-center text-destructive">
          <p>{error}</p>
        </div>
      ) : tasks.length === 0 ? (
        <div className="card p-8 text-center">
          <p className="text-muted-foreground">暂无查询记录</p>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>药品名称</th>
                  <th>状态</th>
                  <th>创建时间</th>
                  <th>更新时间</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr key={task.task_id}>
                    <td className="font-medium">{task.drug_name}</td>
                    <td>
                      <span className={statusConfig[task.status]?.className || statusConfig.PENDING.className}>
                        {statusConfig[task.status]?.label || task.status}
                      </span>
                    </td>
                    <td className="text-muted-foreground">{formatDate(task.created_at)}</td>
                    <td className="text-muted-foreground">{formatDate(task.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
