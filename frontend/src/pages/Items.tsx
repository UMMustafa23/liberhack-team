import { Check, Plus, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, type Item } from "../api";
import { Button, Card, ErrorText, Input, PageHeader } from "../components/ui";

// Full CRUD example + an AI action per item. Copy this page for your main entity.
export default function Items() {
  const [items, setItems] = useState<Item[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [insights, setInsights] = useState<Record<number, { summary: string; tags: string[] } | "loading">>({});

  const load = (q = query) => api.listItems(q).then(setItems).catch((e) => setError(e.message));
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function add(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      const item = await api.createItem({ title, description, category: "general" });
      setItems([item, ...items]);
      setTitle("");
      setDescription("");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function toggle(item: Item) {
    const updated = await api.updateItem(item.id, { done: !item.done });
    setItems(items.map((i) => (i.id === item.id ? updated : i)));
  }

  async function remove(id: number) {
    await api.deleteItem(id);
    setItems(items.filter((i) => i.id !== id));
  }

  async function analyze(id: number) {
    setInsights((s) => ({ ...s, [id]: "loading" }));
    try {
      const res = await api.analyzeItem(id);
      setInsights((s) => ({ ...s, [id]: res }));
    } catch (err) {
      setError((err as Error).message);
      setInsights((s) => {
        const { [id]: _, ...rest } = s;
        return rest;
      });
    }
  }

  return (
    <>
      <PageHeader title="Items" subtitle="Create, track and analyze with AI." />

      <Card>
        <form onSubmit={add} className="flex flex-col gap-3 sm:flex-row">
          <Input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <Input placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
          <Button type="submit"><Plus size={16} /> Add</Button>
        </form>
      </Card>

      <div className="mt-4">
        <Input
          placeholder="Search…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            load(e.target.value);
          }}
        />
      </div>
      <div className="mt-2"><ErrorText>{error}</ErrorText></div>

      <div className="mt-4 space-y-3">
        {items.map((item) => {
          const insight = insights[item.id];
          return (
            <Card key={item.id} className="!p-4">
              <div className="flex items-start gap-3">
                <button
                  onClick={() => toggle(item)}
                  className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border ${
                    item.done ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300"
                  }`}
                  aria-label="Toggle done"
                >
                  {item.done && <Check size={14} />}
                </button>
                <div className="min-w-0 flex-1">
                  <div className={`font-medium ${item.done ? "text-slate-400 line-through" : ""}`}>{item.title}</div>
                  {item.description && <div className="mt-0.5 text-sm text-slate-500">{item.description}</div>}
                  {insight && insight !== "loading" && (
                    <div className="mt-3 rounded-xl bg-brand-50 p-3 text-sm">
                      <div className="text-brand-700">{insight.summary}</div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {insight.tags.map((t) => (
                          <span key={t} className="rounded-full bg-white px-2 py-0.5 text-xs text-brand-700">#{t}</span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
                <Button variant="ghost" className="!px-2" onClick={() => analyze(item.id)} disabled={insight === "loading"} title="Analyze with AI">
                  <Sparkles size={16} className={insight === "loading" ? "animate-pulse" : ""} />
                </Button>
                <Button variant="danger" className="!px-2" onClick={() => remove(item.id)} title="Delete">
                  <Trash2 size={16} />
                </Button>
              </div>
            </Card>
          );
        })}
        {items.length === 0 && <p className="py-8 text-center text-sm text-slate-400">No items yet. Add one above.</p>}
      </div>
    </>
  );
}
