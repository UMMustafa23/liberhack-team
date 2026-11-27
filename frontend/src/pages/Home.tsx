import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Item } from "../api";
import { useAuth } from "../auth";
import { Card, PageHeader } from "../components/ui";

// Dashboard: the first screen judges see. Put your most impressive numbers/feature here.
export default function Home() {
  const { user } = useAuth();
  const [items, setItems] = useState<Item[]>([]);

  useEffect(() => {
    api.listItems().then(setItems).catch(() => {});
  }, []);

  const done = items.filter((i) => i.done).length;
  const stats = [
    { label: "Total items", value: items.length },
    { label: "Completed", value: done },
    { label: "Open", value: items.length - done },
  ];

  return (
    <>
      <PageHeader title={`Hi, ${user?.name.split(" ")[0]} 👋`} subtitle="Here's what's happening today." />
      <div className="grid gap-4 sm:grid-cols-3">
        {stats.map((s) => (
          <Card key={s.label}>
            <div className="text-sm text-slate-500">{s.label}</div>
            <div className="mt-1 text-3xl font-semibold">{s.value}</div>
          </Card>
        ))}
      </div>
      <Card className="mt-6">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Recent</h2>
          <Link to="/items" className="text-sm text-brand-600">See all</Link>
        </div>
        <ul className="mt-3 divide-y divide-slate-100">
          {items.slice(0, 5).map((i) => (
            <li key={i.id} className="py-2.5 text-sm">{i.title}</li>
          ))}
          {items.length === 0 && <li className="py-2.5 text-sm text-slate-400">Nothing yet.</li>}
        </ul>
      </Card>
    </>
  );
}
