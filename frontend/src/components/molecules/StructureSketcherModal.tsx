import React, { useState, useRef, useEffect } from "react";
import { X, Check, Trash2 } from "lucide-react";
import { Language, translations } from "../../lib/i18n";

interface SketchAtom {
  id: number;
  x: number;
  y: number;
  element: string;
}

interface SketchBond {
  id: number;
  from: number;
  to: number;
  order: number;
}

interface StructureSketcherModalProps {
  isOpen: boolean;
  onClose: () => void;
  onApply: (smiles: string, name?: string) => void;
  lang?: Language;
}

const COMMON_ELEMENTS = ["C", "N", "O", "S", "P", "F", "Cl", "Br", "Cu", "Fe"];

export const StructureSketcherModal: React.FC<StructureSketcherModalProps> = ({
  isOpen,
  onClose,
  onApply,
  lang = "en",
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [selectedElement, setSelectedElement] = useState("C");
  const [atoms, setAtoms] = useState<SketchAtom[]>([]);
  const [bonds, setBonds] = useState<SketchBond[]>([]);
  const [dragStartAtomId, setDragStartAtomId] = useState<number | null>(null);
  const [currentMousePos, setCurrentMousePos] = useState<{ x: number; y: number } | null>(null);
  const t = translations[lang];

  useEffect(() => {
    if (!isOpen || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Subtle grid background
    ctx.strokeStyle = "rgba(160, 160, 160, 0.08)";
    ctx.lineWidth = 1;
    const gridSize = 24;
    for (let x = 0; x < canvas.width; x += gridSize) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, canvas.height);
      ctx.stroke();
    }
    for (let y = 0; y < canvas.height; y += gridSize) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(canvas.width, y);
      ctx.stroke();
    }

    // Render Bonds
    bonds.forEach((bond) => {
      const a1 = atoms.find((a) => a.id === bond.from);
      const a2 = atoms.find((a) => a.id === bond.to);
      if (!a1 || !a2) return;

      const dx = a2.x - a1.x;
      const dy = a2.y - a1.y;
      const len = Math.hypot(dx, dy);
      if (len === 0) return;

      const nx = -dy / len;
      const ny = dx / len;

      ctx.strokeStyle = "#71717A";
      ctx.lineWidth = 2.5;

      if (bond.order === 1) {
        ctx.beginPath();
        ctx.moveTo(a1.x, a1.y);
        ctx.lineTo(a2.x, a2.y);
        ctx.stroke();
      } else if (bond.order === 2) {
        const offset = 3.5;
        ctx.beginPath();
        ctx.moveTo(a1.x + nx * offset, a1.y + ny * offset);
        ctx.lineTo(a2.x + nx * offset, a2.y + ny * offset);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(a1.x - nx * offset, a1.y - ny * offset);
        ctx.lineTo(a2.x - nx * offset, a2.y - ny * offset);
        ctx.stroke();
      } else if (bond.order === 3) {
        const offset = 5.0;
        ctx.beginPath();
        ctx.moveTo(a1.x + nx * offset, a1.y + ny * offset);
        ctx.lineTo(a2.x + nx * offset, a2.y + ny * offset);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(a1.x, a1.y);
        ctx.lineTo(a2.x, a2.y);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(a1.x - nx * offset, a1.y - ny * offset);
        ctx.lineTo(a2.x - nx * offset, a2.y - ny * offset);
        ctx.stroke();
      }
    });

    // Render Dragging bond line
    if (dragStartAtomId !== null && currentMousePos) {
      const a1 = atoms.find((a) => a.id === dragStartAtomId);
      if (a1) {
        ctx.strokeStyle = "#3B82F6";
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(a1.x, a1.y);
        ctx.lineTo(currentMousePos.x, currentMousePos.y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Render Atoms
    atoms.forEach((atom) => {
      ctx.beginPath();
      ctx.arc(atom.x, atom.y, 14, 0, Math.PI * 2);
      ctx.fillStyle = "#27272A";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#52525B";
      ctx.stroke();

      ctx.fillStyle = "#FAFAFA";
      ctx.font = "bold 13px 'Inter', sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(atom.element, atom.x, atom.y);
    });
  }, [isOpen, atoms, bonds, dragStartAtomId, currentMousePos]);

  useEffect(() => {
    if (!isOpen || dragStartAtomId === null) return;
    const onWinMouseUp = () => setDragStartAtomId(null);
    window.addEventListener("mouseup", onWinMouseUp);
    return () => window.removeEventListener("mouseup", onWinMouseUp);
  }, [isOpen, dragStartAtomId]);

  if (!isOpen) return null;

  const getCanvasCoords = (e: { clientX: number; clientY: number }) => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    const scaleX = rect.width > 0 ? canvas.width / rect.width : 1;
    const scaleY = rect.height > 0 ? canvas.height / rect.height : 1;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handleCanvasMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!canvasRef.current) return;
    const { x, y } = getCanvasCoords(e);

    const clickedAtom = atoms.find((a) => Math.hypot(a.x - x, a.y - y) <= 18);

    if (clickedAtom) {
      setDragStartAtomId(clickedAtom.id);
    } else {
      const newAtom: SketchAtom = {
        id: Date.now() + Math.floor(Math.random() * 1000),
        x,
        y,
        element: selectedElement,
      };
      setAtoms([...atoms, newAtom]);
    }
  };

  const handleCanvasMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!canvasRef.current) return;
    setCurrentMousePos(getCanvasCoords(e));
  };

  const handleCanvasMouseUp = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (dragStartAtomId === null || !canvasRef.current) {
      setDragStartAtomId(null);
      return;
    }

    const { x, y } = getCanvasCoords(e);
    const targetAtom = atoms.find((a) => Math.hypot(a.x - x, a.y - y) <= 20);

    if (targetAtom && targetAtom.id !== dragStartAtomId) {
      const existingBond = bonds.find(
        (b) =>
          (b.from === dragStartAtomId && b.to === targetAtom.id) ||
          (b.from === targetAtom.id && b.to === dragStartAtomId)
      );

      if (existingBond) {
        setBonds(
          bonds.map((b) =>
            b.id === existingBond.id ? { ...b, order: (b.order % 3) + 1 } : b
          )
        );
      } else {
        setBonds([
          ...bonds,
          {
            id: Date.now() + Math.random(),
            from: dragStartAtomId,
            to: targetAtom.id,
            order: 1,
          },
        ]);
      }
    }

    setDragStartAtomId(null);
  };

  const addBenzeneRing = () => {
    const cx = 280;
    const cy = 160;
    const r = 50;
    const newAtoms: SketchAtom[] = [];
    const newBonds: SketchBond[] = [];
    const baseId = Date.now();

    for (let i = 0; i < 6; i++) {
      const angle = (i * Math.PI) / 3 - Math.PI / 6;
      newAtoms.push({
        id: baseId + i,
        x: cx + r * Math.cos(angle),
        y: cy + r * Math.sin(angle),
        element: "C",
      });
    }

    for (let i = 0; i < 6; i++) {
      newBonds.push({
        id: baseId + 10 + i,
        from: baseId + i,
        to: baseId + ((i + 1) % 6),
        order: i % 2 === 0 ? 2 : 1,
      });
    }

    setAtoms([...atoms, ...newAtoms]);
    setBonds([...bonds, ...newBonds]);
  };

  const deriveSmiles = (): string => {
    if (atoms.length === 0) return "";
    // Build adjacency list from actual drawn atoms & bonds
    const adj = new Map<number, { to: number; order: number }[]>();
    atoms.forEach((a) => adj.set(a.id, []));
    bonds.forEach((b) => {
      if (adj.has(b.from) && adj.has(b.to)) {
        adj.get(b.from)!.push({ to: b.to, order: b.order });
        adj.get(b.to)!.push({ to: b.from, order: b.order });
      }
    });
    const byId = new Map(atoms.map((a) => [a.id, a]));
    const visited = new Set<number>();
    const onStack = new Map<number, number>();
    const ringPairs = new Map<string, number>();
    let nextRing = 1;

    const bondSymbol = (order: number) => (order === 2 ? "=" : order === 3 ? "#" : "");
    const edgeKey = (u: number, v: number) => (u < v ? `${u}-${v}` : `${v}-${u}`);

    // Pass 1: discover ring-closure edges via DFS
    const findRings = (u: number, parent: number | null) => {
      visited.add(u);
      onStack.set(u, 1);
      for (const { to } of adj.get(u) || []) {
        if (to === parent) continue;
        if (!visited.has(to)) {
          findRings(to, u);
        } else if (onStack.has(to)) {
          const key = edgeKey(u, to);
          if (!ringPairs.has(key) && nextRing <= 9) {
            ringPairs.set(key, nextRing++);
          }
        }
      }
      onStack.delete(u);
    };
    atoms.forEach((a) => {
      if (!visited.has(a.id)) findRings(a.id, null);
    });

    // Pass 2: serialize DFS spanning tree with ring closures & branches
    const emitted = new Set<number>();
    const emitNode = (u: number, parent: number | null): string => {
      emitted.add(u);
      const atom = byId.get(u)!;
      const ORGANIC_SUBSET = new Set(["B", "C", "N", "O", "P", "S", "F", "Cl", "Br", "I"]);
      let out = ORGANIC_SUBSET.has(atom.element) ? atom.element : `[${atom.element}]`;

      // Append any ring closures touching this node
      const closures: string[] = [];
      const children: { to: number; order: number }[] = [];
      for (const edge of adj.get(u) || []) {
        if (edge.to === parent) continue;
        const rNum = ringPairs.get(edgeKey(u, edge.to));
        if (rNum !== undefined) {
          closures.push(`${bondSymbol(edge.order)}${rNum}`);
        } else if (!emitted.has(edge.to)) {
          children.push(edge);
        }
      }
      out += closures.join("");

      children.forEach((child, idx) => {
        if (emitted.has(child.to)) return;
        const branch = `${bondSymbol(child.order)}${emitNode(child.to, u)}`;
        out += idx < children.length - 1 ? `(${branch})` : branch;
      });
      return out;
    };

    const fragments: string[] = [];
    atoms.forEach((a) => {
      if (!emitted.has(a.id)) fragments.push(emitNode(a.id, null));
    });
    return fragments.join(".");
  };

  const handleApply = () => {
    const smiles = deriveSmiles();
    if (!smiles) {
      onClose();
      return;
    }
    onApply(smiles, `Drawn Compound (${atoms.length} atoms)`);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-fadeIn">
      <div className="relative w-full max-w-2xl rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-200 dark:border-zinc-800">
          <div>
            <h3 className="text-base font-serif tracking-tight text-zinc-900 dark:text-white">
              {t.sketcherTitle}
            </h3>
            <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
              {t.sketcherDesc}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Toolbar */}
        <div className="flex items-center justify-between px-6 py-2.5 border-b border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-black">
          <div className="flex items-center space-x-1">
            {COMMON_ELEMENTS.map((elem) => (
              <button
                key={elem}
                onClick={() => setSelectedElement(elem)}
                className={`w-7 h-7 rounded-lg text-xs font-mono font-bold transition-smooth ${
                  selectedElement === elem
                    ? "bg-zinc-900 text-white dark:bg-white dark:text-black"
                    : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200 dark:hover:bg-zinc-900"
                }`}
              >
                {elem}
              </button>
            ))}
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={addBenzeneRing}
              className="px-2.5 py-1 text-xs rounded-lg border border-zinc-200 dark:border-zinc-800 text-zinc-700 dark:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
            >
              + Benzene
            </button>
            <button
              onClick={() => {
                setAtoms([]);
                setBonds([]);
              }}
              title={t.clear}
              className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Canvas Area */}
        <div className="p-4 flex justify-center bg-zinc-100 dark:bg-black">
          <canvas
            ref={canvasRef}
            width={580}
            height={300}
            onMouseDown={handleCanvasMouseDown}
            onMouseMove={handleCanvasMouseMove}
            onMouseUp={handleCanvasMouseUp}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 cursor-crosshair block"
          />
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-3.5 border-t border-zinc-200 dark:border-zinc-800">
          <div className="text-xs text-zinc-500 dark:text-zinc-400 font-mono">
            SMILES: <span className="text-zinc-900 dark:text-white font-semibold">{deriveSmiles() || "—"}</span>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={onClose}
              className="px-4 py-2 text-xs font-medium rounded-lg text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
            >
              {t.cancel}
            </button>
            <button
              onClick={handleApply}
              disabled={atoms.length === 0}
              className="px-4 py-2 text-xs font-semibold rounded-lg bg-zinc-900 text-white dark:bg-white dark:text-black hover:bg-zinc-800 dark:hover:bg-zinc-200 disabled:opacity-40 transition-smooth"
            >
              {t.apply}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
