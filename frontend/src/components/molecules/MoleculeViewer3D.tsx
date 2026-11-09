import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import {
  RotateCcw,
  Maximize2,
  Minimize2,
  Play,
  Pause,
  AlertTriangle,
  MousePointer,
  ZoomIn,
  Move,
} from "lucide-react";
import { AtomRecord, MolecularStructurePayload } from "../../types";
import { Language, translations } from "../../lib/i18n";

// CPK Color Palette (Angstroms)
const CPK_COLORS: Record<string, { color: number; hex: string; radius: number; vdwRadius: number; name: string }> = {
  H: { color: 0xe2e8f0, hex: "#E2E8F0", radius: 0.32, vdwRadius: 1.2, name: "Hydrogen" },
  C: { color: 0x3f3f46, hex: "#3F3F46", radius: 0.52, vdwRadius: 1.7, name: "Carbon" },
  N: { color: 0x3b82f6, hex: "#3B82F6", radius: 0.50, vdwRadius: 1.55, name: "Nitrogen" },
  O: { color: 0xef4444, hex: "#EF4444", radius: 0.48, vdwRadius: 1.52, name: "Oxygen" },
  F: { color: 0x10b981, hex: "#10B981", radius: 0.48, vdwRadius: 1.47, name: "Fluorine" },
  CL: { color: 0x059669, hex: "#059669", radius: 0.62, vdwRadius: 1.75, name: "Chlorine" },
  BR: { color: 0xd97706, hex: "#D97706", radius: 0.72, vdwRadius: 1.85, name: "Bromine" },
  I: { color: 0x8b5cf6, hex: "#8B5CF6", radius: 0.85, vdwRadius: 1.98, name: "Iodine" },
  P: { color: 0xf97316, hex: "#F97316", radius: 0.62, vdwRadius: 1.8, name: "Phosphorus" },
  S: { color: 0xeab308, hex: "#EAB308", radius: 0.62, vdwRadius: 1.8, name: "Sulfur" },
  CU: { color: 0xc2410c, hex: "#C2410C", radius: 0.78, vdwRadius: 1.4, name: "Copper" },
  FE: { color: 0xe06e10, hex: "#E06E10", radius: 0.78, vdwRadius: 1.56, name: "Iron" },
  HE: { color: 0x38bdf8, hex: "#38BDF8", radius: 0.45, vdwRadius: 1.4, name: "Helium" },
  NA: { color: 0x6366f1, hex: "#6366F1", radius: 0.75, vdwRadius: 2.27, name: "Sodium" },
  CA: { color: 0x14b8a6, hex: "#14B8A6", radius: 0.80, vdwRadius: 2.31, name: "Calcium" },
  DEFAULT: { color: 0xa1a1aa, hex: "#A1A1AA", radius: 0.5, vdwRadius: 1.6, name: "Unknown" },
};

function getAtomInfo(elem: string) {
  return CPK_COLORS[elem.toUpperCase()] || CPK_COLORS.DEFAULT;
}

export type RepresentationMode = "ball-and-stick" | "spacefill" | "stick" | "wireframe";

interface MoleculeViewer3DProps {
  structure?: MolecularStructurePayload | null;
  trajectoryAtoms?: AtomRecord[] | null;
  title?: string;
  subtitle?: string;
  height?: string;
  autoRotateDefault?: boolean;
  theme?: "light" | "dark";
  lang?: Language;
}

export const MoleculeViewer3D: React.FC<MoleculeViewer3DProps> = ({
  structure,
  trajectoryAtoms,
  title,
  subtitle,
  height = "480px",
  autoRotateDefault = false,
  theme = "dark",
  lang = "en",
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [representation, setRepresentation] = useState<RepresentationMode>("ball-and-stick");
  const [autoRotate, setAutoRotate] = useState(autoRotateDefault);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [webGLError, setWebGLError] = useState<string | null>(null);
  const [hoveredAtom, setHoveredAtom] = useState<{
    atom: AtomRecord;
    screenX: number;
    screenY: number;
  } | null>(null);

  const t = translations[lang];

  // Three.js internal references
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const moleculeGroupRef = useRef<THREE.Group | null>(null);
  const atomMeshesRef = useRef<{ mesh: THREE.Mesh; atom: AtomRecord }[]>([]);
  const isDraggingRef = useRef(false);
  const isPanningRef = useRef(false);
  const previousMousePositionRef = useRef({ x: 0, y: 0 });
  const mouseVelocityRef = useRef({ x: 0, y: 0 });

  // Initialize Three.js scene
  useEffect(() => {
    if (!canvasRef.current || !containerRef.current) return;

    try {
      const width = containerRef.current.clientWidth || 600;
      const heightPx = containerRef.current.clientHeight || 480;

      const scene = new THREE.Scene();
      sceneRef.current = scene;

      const camera = new THREE.PerspectiveCamera(45, width / heightPx, 0.1, 1000);
      camera.position.set(0, 0, 14);
      cameraRef.current = camera;

      const renderer = new THREE.WebGLRenderer({
        canvas: canvasRef.current,
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
      renderer.setSize(width, heightPx);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.15;
      rendererRef.current = renderer;

      // Lights (Minimal & Neutral)
      const ambientLight = new THREE.AmbientLight(0xffffff, 0.85);
      scene.add(ambientLight);

      const dirLight1 = new THREE.DirectionalLight(0xffffff, 1.3);
      dirLight1.position.set(10, 14, 12);
      scene.add(dirLight1);

      const dirLight2 = new THREE.DirectionalLight(0xffffff, 0.5);
      dirLight2.position.set(-10, -10, -8);
      scene.add(dirLight2);

      const group = new THREE.Group();
      scene.add(group);
      moleculeGroupRef.current = group;

      // Smooth Animation Loop
      let animationFrameId: number;
      const animate = () => {
        animationFrameId = requestAnimationFrame(animate);

        if (moleculeGroupRef.current) {
          if (autoRotate && !isDraggingRef.current) {
            moleculeGroupRef.current.rotation.y += 0.005;
          }

          // Smooth inertia damping
          if (!isDraggingRef.current) {
            moleculeGroupRef.current.rotation.y += mouseVelocityRef.current.x;
            moleculeGroupRef.current.rotation.x += mouseVelocityRef.current.y;
            mouseVelocityRef.current.x *= 0.92;
            mouseVelocityRef.current.y *= 0.92;
          }
        }

        renderer.render(scene, camera);
      };
      animate();

      const handleResize = () => {
        if (!containerRef.current || !renderer || !camera) return;
        const w = containerRef.current.clientWidth;
        const h = containerRef.current.clientHeight;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      };

      window.addEventListener("resize", handleResize);

      return () => {
        cancelAnimationFrame(animationFrameId);
        window.removeEventListener("resize", handleResize);
        renderer.dispose();
      };
    } catch (e: any) {
      setWebGLError("WebGL is not supported on this browser or GPU.");
    }
  }, []);

  // Update molecular geometry whenever structure, trajectory, or representation changes
  useEffect(() => {
    const group = moleculeGroupRef.current;
    if (!group) return;

    // Clear previous geometries and meshes
    while (group.children.length > 0) {
      const obj = group.children[0];
      group.remove(obj);
      if ((obj as any).geometry) (obj as any).geometry.dispose();
      if ((obj as any).material) {
        if (Array.isArray((obj as any).material)) {
          (obj as any).material.forEach((m: any) => m.dispose());
        } else {
          (obj as any).material.dispose();
        }
      }
    }
    atomMeshesRef.current = [];

    const atomsToRender: AtomRecord[] =
      trajectoryAtoms && trajectoryAtoms.length > 0
        ? trajectoryAtoms
        : structure?.atoms || [];

    if (atomsToRender.length === 0) return;

    const atomSphereGeom = new THREE.SphereGeometry(1, 32, 24);
    const atomLookup: Record<string, { x: number; y: number; z: number }> = {};

    // 1. Render Atoms
    atomsToRender.forEach((atom) => {
      const info = getAtomInfo(atom.element);
      let scale = info.radius;
      if (representation === "spacefill") {
        scale = info.vdwRadius * 0.95;
      } else if (representation === "stick" || representation === "wireframe") {
        scale = 0.22;
      }

      const mat = new THREE.MeshStandardMaterial({
        color: info.color,
        roughness: 0.3,
        metalness: 0.1,
        wireframe: representation === "wireframe",
      });

      const sphere = new THREE.Mesh(atomSphereGeom, mat);
      sphere.scale.set(scale, scale, scale);
      sphere.position.set(atom.x, atom.y, atom.z);
      sphere.userData = { atomId: atom.atomId, atom };

      group.add(sphere);
      atomMeshesRef.current.push({ mesh: sphere, atom });
      atomLookup[atom.atomId] = { x: atom.x, y: atom.y, z: atom.z };
    });

    // 2. Render Bonds (if bonds exist or infer by distance)
    const bondsToRender = structure?.bonds || [];

    if (bondsToRender.length > 0 && representation !== "spacefill") {
      const bondCylinderGeom = new THREE.CylinderGeometry(1, 1, 1, 16);
      const bondColor = theme === "dark" ? 0x71717a : 0xa1a1aa;

      bondsToRender.forEach((bond) => {
        const p1 = atomLookup[bond.atomId1];
        const p2 = atomLookup[bond.atomId2];
        if (!p1 || !p2) return;

        const v1 = new THREE.Vector3(p1.x, p1.y, p1.z);
        const v2 = new THREE.Vector3(p2.x, p2.y, p2.z);
        const distance = v1.distanceTo(v2);
        if (distance > 3.6) return;

        const midpoint = new THREE.Vector3().addVectors(v1, v2).multiplyScalar(0.5);
        const up = new THREE.Vector3(0, 1, 0);
        const direction = new THREE.Vector3().subVectors(v2, v1).normalize();

        const radius = representation === "stick" ? 0.14 : 0.1;
        const bondMat = new THREE.MeshStandardMaterial({
          color: bondColor,
          roughness: 0.4,
          metalness: 0.1,
        });

        // Double bond rendering
        if (bond.order >= 2.0) {
          const offset = new THREE.Vector3(0, 0, 0.09);
          [-1, 1].forEach((sign) => {
            const cylinder = new THREE.Mesh(bondCylinderGeom, bondMat);
            cylinder.scale.set(radius * 0.75, distance, radius * 0.75);
            cylinder.position.copy(midpoint).add(offset.clone().multiplyScalar(sign));
            cylinder.quaternion.setFromUnitVectors(up, direction);
            group.add(cylinder);
          });
        } else {
          // Single bond
          const cylinder = new THREE.Mesh(bondCylinderGeom, bondMat);
          cylinder.scale.set(radius, distance, radius);
          cylinder.position.copy(midpoint);
          cylinder.quaternion.setFromUnitVectors(up, direction);
          group.add(cylinder);
        }
      });
    } else if (bondsToRender.length === 0 && representation !== "spacefill" && atomsToRender.length > 1) {
      // Distance-based bond inference
      const bondCylinderGeom = new THREE.CylinderGeometry(0.09, 0.09, 1, 16);
      const bondMat = new THREE.MeshStandardMaterial({
        color: theme === "dark" ? 0x71717a : 0xa1a1aa,
        roughness: 0.4,
      });
      const up = new THREE.Vector3(0, 1, 0);

      for (let i = 0; i < atomsToRender.length; i++) {
        for (let j = i + 1; j < atomsToRender.length; j++) {
          const a1 = atomsToRender[i];
          const a2 = atomsToRender[j];
          const d = Math.hypot(a1.x - a2.x, a1.y - a2.y, a1.z - a2.z);
          const maxBondDist = a1.element === "H" || a2.element === "H" ? 1.3 : 1.78;

          if (d > 0.4 && d <= maxBondDist) {
            const v1 = new THREE.Vector3(a1.x, a1.y, a1.z);
            const v2 = new THREE.Vector3(a2.x, a2.y, a2.z);
            const midpoint = new THREE.Vector3().addVectors(v1, v2).multiplyScalar(0.5);
            const direction = new THREE.Vector3().subVectors(v2, v1).normalize();

            const cylinder = new THREE.Mesh(bondCylinderGeom, bondMat);
            cylinder.scale.set(1, d, 1);
            cylinder.position.copy(midpoint);
            cylinder.quaternion.setFromUnitVectors(up, direction);
            group.add(cylinder);
          }
        }
      }
    }
  }, [structure, trajectoryAtoms, representation, theme]);

  // Smooth mouse drag and pan controls
  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.button === 2) {
      isPanningRef.current = true;
    } else {
      isDraggingRef.current = true;
    }
    previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (isPanningRef.current && moleculeGroupRef.current) {
      const deltaX = e.clientX - previousMousePositionRef.current.x;
      const deltaY = e.clientY - previousMousePositionRef.current.y;
      moleculeGroupRef.current.position.x += deltaX * 0.015;
      moleculeGroupRef.current.position.y -= deltaY * 0.015;
      previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
    } else if (isDraggingRef.current && moleculeGroupRef.current) {
      const deltaX = e.clientX - previousMousePositionRef.current.x;
      const deltaY = e.clientY - previousMousePositionRef.current.y;

      moleculeGroupRef.current.rotation.y += deltaX * 0.008;
      moleculeGroupRef.current.rotation.x += deltaY * 0.008;

      mouseVelocityRef.current = { x: deltaX * 0.004, y: deltaY * 0.004 };
      previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
    } else {
      // Raycasting for atom hover
      if (!canvasRef.current || !cameraRef.current || atomMeshesRef.current.length === 0) return;
      const rect = canvasRef.current.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      const y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      const raycaster = new THREE.Raycaster();
      raycaster.setFromCamera(new THREE.Vector2(x, y), cameraRef.current);
      const meshes = atomMeshesRef.current.map((item) => item.mesh);
      const intersects = raycaster.intersectObjects(meshes);

      if (intersects.length > 0) {
        const hit = intersects[0].object.userData.atom as AtomRecord;
        setHoveredAtom({
          atom: hit,
          screenX: e.clientX - rect.left,
          screenY: e.clientY - rect.top,
        });
      } else {
        setHoveredAtom(null);
      }
    }
  };

  const handleMouseUp = () => {
    isDraggingRef.current = false;
    isPanningRef.current = false;
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    if (!cameraRef.current) return;
    cameraRef.current.position.z += e.deltaY * 0.015;
    cameraRef.current.position.z = Math.max(3.5, Math.min(35, cameraRef.current.position.z));
  };

  const resetCamera = useCallback(() => {
    if (cameraRef.current && moleculeGroupRef.current) {
      cameraRef.current.position.set(0, 0, 14);
      moleculeGroupRef.current.position.set(0, 0, 0);
      moleculeGroupRef.current.rotation.set(0, 0, 0);
      mouseVelocityRef.current = { x: 0, y: 0 };
    }
  }, []);

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen().then(() => setIsFullscreen(true));
    } else {
      document.exitFullscreen().then(() => setIsFullscreen(false));
    }
  };

  return (
    <div
      ref={containerRef}
      className={`relative w-full rounded-2xl overflow-hidden border border-zinc-200 dark:border-zinc-800 bg-zinc-50/50 dark:bg-black select-none transition-smooth ${
        isFullscreen ? "h-screen" : ""
      }`}
      style={{ height: isFullscreen ? "100vh" : height }}
    >
      {/* 3D WebGL Canvas */}
      <canvas
        ref={canvasRef}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onContextMenu={(e) => e.preventDefault()}
        onMouseLeave={() => {
          isDraggingRef.current = false;
          isPanningRef.current = false;
          setHoveredAtom(null);
        }}
        onWheel={handleWheel}
        className="w-full h-full cursor-grab active:cursor-grabbing block"
      />

      {/* WebGL Error Fallback */}
      {webGLError && (
        <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-zinc-100 dark:bg-black">
          <AlertTriangle className="w-8 h-8 text-zinc-500 mb-2" />
          <h4 className="text-sm font-semibold text-zinc-900 dark:text-white mb-1">
            3D Graphics Unsupported
          </h4>
          <p className="text-xs text-zinc-500 max-w-sm">{webGLError}</p>
        </div>
      )}

      {/* Header Info Overlay */}
      {(title || subtitle) && (
        <div className="absolute top-3.5 left-4 pointer-events-none z-10">
          {title && (
            <h3 className="text-sm font-serif tracking-tight text-zinc-900 dark:text-white">
              {title}
            </h3>
          )}
          {subtitle && (
            <p className="text-xs font-mono text-zinc-500 dark:text-zinc-400 mt-0.5">
              {subtitle}
            </p>
          )}
        </div>
      )}

      {/* Atom Hover Tooltip */}
      {hoveredAtom && (
        <div
          className="absolute z-30 pointer-events-none transform -translate-x-1/2 -translate-y-full mb-2.5 px-3 py-1.5 rounded-lg border border-zinc-300 dark:border-zinc-800 bg-white/95 dark:bg-black/95 shadow-md text-xs animate-fadeIn"
          style={{ left: hoveredAtom.screenX, top: hoveredAtom.screenY }}
        >
          <div className="flex items-center space-x-2">
            <span
              className="w-2.5 h-2.5 rounded-full inline-block"
              style={{ backgroundColor: getAtomInfo(hoveredAtom.atom.element).hex }}
            />
            <span className="font-semibold text-zinc-900 dark:text-white">
              {getAtomInfo(hoveredAtom.atom.element).name} ({hoveredAtom.atom.element})
            </span>
          </div>
          <div className="text-[10px] text-zinc-500 font-mono mt-0.5">
            {hoveredAtom.atom.x.toFixed(2)}, {hoveredAtom.atom.y.toFixed(2)}, {hoveredAtom.atom.z.toFixed(2)} Å
          </div>
        </div>
      )}

      {/* Inside Bottom Stamp Guide Badge */}
      <div className="absolute bottom-3.5 left-4 z-20 hidden md:flex items-center space-x-2.5 px-3 py-1.5 rounded-full border border-zinc-200/90 dark:border-zinc-800 bg-white/80 dark:bg-black/80 backdrop-blur-sm text-[10px] font-mono text-zinc-500 dark:text-zinc-400 select-none shadow-sm pointer-events-none">
        <span className="flex items-center space-x-1">
          <MousePointer className="w-3 h-3 text-zinc-400 dark:text-zinc-500" />
          <span>{lang === "bn" ? "ঘোরান (ড্র্যাগ)" : "Rotate (Drag)"}</span>
        </span>
        <span className="w-1 h-1 rounded-full bg-zinc-300 dark:bg-zinc-700" />
        <span className="flex items-center space-x-1">
          <ZoomIn className="w-3 h-3 text-zinc-400 dark:text-zinc-500" />
          <span>{lang === "bn" ? "জুম (স্ক্রল)" : "Zoom (Scroll)"}</span>
        </span>
        <span className="w-1 h-1 rounded-full bg-zinc-300 dark:bg-zinc-700" />
        <span className="flex items-center space-x-1">
          <Move className="w-3 h-3 text-zinc-400 dark:text-zinc-500" />
          <span>{lang === "bn" ? "প্যান (রাইট ক্লিক)" : "Pan (Right Click)"}</span>
        </span>
      </div>

      {/* Minimal Floating Controls */}
      <div className="absolute bottom-3.5 right-4 z-20 flex items-center space-x-1 px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white/90 dark:bg-black/90 shadow-md">
        {(["ball-and-stick", "spacefill", "stick", "wireframe"] as RepresentationMode[]).map((mode) => (
          <button
            key={mode}
            onClick={() => setRepresentation(mode)}
            className={`px-2 py-1 text-[11px] font-medium rounded-lg transition-smooth ${
              representation === mode
                ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold"
                : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900"
            }`}
          >
            {mode === "ball-and-stick" ? t.ballAndStick : mode === "spacefill" ? t.spacefill : mode === "stick" ? t.stick : t.wireframe}
          </button>
        ))}

        <div className="w-[1px] h-3.5 bg-zinc-200 dark:border-zinc-800 mx-1" />

        {/* Rotate Toggle */}
        <button
          onClick={() => setAutoRotate(!autoRotate)}
          title={t.autoRotate}
          className={`p-1 rounded-lg transition-smooth ${
            autoRotate
              ? "text-zinc-900 dark:text-white bg-zinc-200 dark:bg-zinc-800"
              : "text-zinc-500 hover:text-zinc-900 dark:hover:text-white"
          }`}
        >
          {autoRotate ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
        </button>

        {/* Reset Camera */}
        <button
          onClick={resetCamera}
          title={t.resetCamera}
          className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white transition-smooth"
        >
          <RotateCcw className="w-3.5 h-3.5" />
        </button>

        {/* Fullscreen */}
        <button
          onClick={toggleFullscreen}
          title={t.fullscreen}
          className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white transition-smooth"
        >
          {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
        </button>
      </div>
    </div>
  );
};
