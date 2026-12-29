import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import {
  RotateCcw,
  Maximize2,
  Minimize2,
  Play,
  Pause,
  AlertTriangle,
  AlertCircle,
  MousePointer,
  ZoomIn,
  ZoomOut,
  Move,
  ChevronUp,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Loader2,
  CheckCircle2,
  Sparkles,
  FileText,
  HelpCircle,
} from "lucide-react";
import {
  AtomRecord,
  MolecularStructurePayload,
  StructureAvailabilityStatus,
  RepresentationMode,
} from "../../types";
import { Language, translations } from "../../lib/i18n";
import { api } from "../../services/api";
import { getElementData } from "../../lib/elements";

function getAtomInfo(elem: string) {
  const data = getElementData(elem);
  const colorInt = parseInt(data.hex.slice(1), 16);
  // Display radius scales smoothly from ASE covalent radius (keeps H smaller, metals slightly larger)
  const displayRadius = Math.max(0.28, Math.min(0.88, data.covalentRadius * 0.56 + 0.12));
  return {
    color: Number.isNaN(colorInt) ? 0xa1a1aa : colorInt,
    hex: data.hex,
    radius: displayRadius,
    covalentRadius: data.covalentRadius,
    vdwRadius: data.vdwRadius,
    name: data.name,
  };
}

function getUnitCellCorners(lv?: number[][] | null): THREE.Vector3[] | null {
  if (!Array.isArray(lv) || lv.length !== 3) return null;
  for (let i = 0; i < 3; i++) {
    const row = lv[i];
    if (!Array.isArray(row) || row.length !== 3) return null;
    for (let j = 0; j < 3; j++) {
      if (typeof row[j] !== "number" || !Number.isFinite(row[j])) return null;
    }
  }
  const [a, b, c] = lv;
  const det =
    a[0] * (b[1] * c[2] - b[2] * c[1]) -
    a[1] * (b[0] * c[2] - b[2] * c[0]) +
    a[2] * (b[0] * c[1] - b[1] * c[0]);
  if (!Number.isFinite(det) || Math.abs(det) <= 1e-6) return null;

  const ox = -0.5 * (a[0] + b[0] + c[0]);
  const oy = -0.5 * (a[1] + b[1] + c[1]);
  const oz = -0.5 * (a[2] + b[2] + c[2]);

  const corners: THREE.Vector3[] = [];
  for (let i = 0; i <= 1; i++) {
    for (let j = 0; j <= 1; j++) {
      for (let k = 0; k <= 1; k++) {
        corners.push(
          new THREE.Vector3(
            ox + i * a[0] + j * b[0] + k * c[0],
            oy + i * a[1] + j * b[1] + k * c[1],
            oz + i * a[2] + j * b[2] + k * c[2]
          )
        );
      }
    }
  }
  return corners;
}

interface MoleculeViewer3DProps {
  structure?: MolecularStructurePayload | null;
  trajectoryAtoms?: AtomRecord[] | null;
  title?: string;
  subtitle?: string;
  height?: string;
  autoRotateDefault?: boolean;
  theme?: "light" | "dark";
  lang?: Language;
  isLoading?: boolean;
  statusOverride?: StructureAvailabilityStatus;
  onRetry3D?: () => void;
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
  isLoading = false,
  statusOverride,
  onRetry3D,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [representation, setRepresentation] = useState<RepresentationMode>("ball-and-stick");
  const [autoRotate, setAutoRotate] = useState(autoRotateDefault);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [webGLError, setWebGLError] = useState<string | null>(null);
  const [dynamic2DSvg, setDynamic2DSvg] = useState<string | null>(null);
  const [zoom2D, setZoom2D] = useState(1);
  const [hoveredAtom, setHoveredAtom] = useState<{
    atom: AtomRecord;
    screenX: number;
    screenY: number;
  } | null>(null);

  // Sanitize SVG via DOMParser allowlist and adapt pure black fills/strokes for dark/light mode
  const sanitized2DSvg = React.useMemo(() => {
    if (!dynamic2DSvg) return null;
    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(dynamic2DSvg, "image/svg+xml");
      const svgEl = doc.documentElement;
      if (!svgEl || svgEl.tagName.toLowerCase() !== "svg" || doc.querySelector("parsererror")) {
        return null;
      }

      const ALLOWED_TAGS = new Set([
        "svg", "g", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon",
        "text", "tspan", "defs", "clippath", "lineargradient", "radialgradient", "stop", "title",
      ]);
      const walk = (el: Element) => {
        for (const child of Array.from(el.children)) {
          if (!ALLOWED_TAGS.has(child.tagName.toLowerCase())) {
            child.remove();
            continue;
          }
          for (const attr of Array.from(child.attributes)) {
            const name = attr.name.toLowerCase();
            const val = attr.value.trim().toLowerCase();
            if (name.startsWith("on") || val.startsWith("javascript:") || val.includes("javascript:")) {
              child.removeAttribute(attr.name);
            }
          }
          walk(child);
        }
      };
      walk(svgEl);

      svgEl.setAttribute("width", "100%");
      svgEl.setAttribute("height", "100%");
      if (!svgEl.getAttribute("preserveAspectRatio")) {
        svgEl.setAttribute("preserveAspectRatio", "xMidYMid meet");
      }

      let svg = new XMLSerializer().serializeToString(svgEl);
      svg = svg.replace(/<rect style=['"]opacity:1\.0;fill:#FFFFFF;.*?<\/rect>/gs, "");
      svg = svg.replace(/stroke:#000000\b/g, "stroke:currentColor");
      svg = svg.replace(/stroke:#000\b/g, "stroke:currentColor");
      svg = svg.replace(/fill:#000000\b/g, "fill:currentColor");
      svg = svg.replace(/fill:#000\b/g, "fill:currentColor");
      svg = svg.replace(/fill=['"]#000000['"]/g, 'fill="currentColor"');
      svg = svg.replace(/fill=['"]#000['"]/g, 'fill="currentColor"');
      return svg;
    } catch {
      return null;
    }
  }, [dynamic2DSvg]);

  // Pan Puck state
  const [isPuckDragging, setIsPuckDragging] = useState(false);
  const puckStartPosRef = useRef<{ x: number; y: number } | null>(null);

  const t = translations[lang] || translations.en;

  // Determine explicit structure availability status
  const computedStatus: StructureAvailabilityStatus = (() => {
    if (statusOverride) return statusOverride;
    if (isLoading) return "loading";
    if (!structure && (!trajectoryAtoms || trajectoryAtoms.length === 0)) {
      return "identity_unresolved";
    }

    if (structure) {
      if (structure.is2dOnly || structure.provenance?.geometry_status === "2d_depicted") {
        return "2d_available";
      }
      if (
        structure.provenance?.geometry_status === "database_computed_3d" ||
        structure.provenance?.geometry_status === "experimental_crystal_3d" ||
        structure.provenance?.geometry_status === "crystal_dft_3d" ||
        structure.provenance?.source === "pubchem" ||
        structure.provenance?.source === "cod" ||
        structure.provenance?.source === "materials_project"
      ) {
        return "3d_available";
      }
      if (
        structure.provenance?.geometry_status === "locally_generated_conformer" ||
        structure.provenance?.geometry_status === "calculator_optimized_geometry" ||
        structure.provenance?.source === "rdkit" ||
        structure.provenance?.source === "openbabel" ||
        structure.provenance?.source === "ase"
      ) {
        return "3d_generated";
      }
      if (
        structure.limitations?.some(
          (l) => l.toLowerCase().includes("unsupported") || l.toLowerCase().includes("electronic")
        )
      ) {
        return "unsupported";
      }
      return "3d_generated";
    }

    return "identity_unresolved";
  })();

  // Automatically switch to Chemical Structure view when only 2D is available,
  // and switch back to 3D ball-and-stick when a real 3D structure loads
  useEffect(() => {
    if (computedStatus === "2d_available") {
      setRepresentation("2d-structure");
    } else if (
      structure &&
      !structure.is2dOnly &&
      structure.provenance?.geometry_status !== "2d_depicted"
    ) {
      setRepresentation((prev) => (prev === "2d-structure" ? "ball-and-stick" : prev));
    }
  }, [computedStatus, structure?.structureId, structure?.is2dOnly, structure?.provenance?.geometry_status]);

  // Dynamically retrieve 2D SVG if missing and in 2d-structure view (cancelled on rapid switches)
  useEffect(() => {
    let cancelled = false;
    if (representation === "2d-structure" && structure && !structure.svg2d && structure.canonicalSmiles) {
      api
        .get2DDepiction(structure.canonicalSmiles)
        .then((res) => {
          if (!cancelled && res?.svg) setDynamic2DSvg(res.svg);
        })
        .catch(() => {
          if (!cancelled) setDynamic2DSvg(null);
        });
    } else if (structure?.svg2d) {
      setDynamic2DSvg(structure.svg2d);
    } else {
      setDynamic2DSvg(null);
    }
    return () => {
      cancelled = true;
    };
  }, [representation, structure?.structureId, structure?.canonicalSmiles, structure?.svg2d]);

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
  const autoRotateRef = useRef(autoRotate);

  useEffect(() => {
    autoRotateRef.current = autoRotate;
  }, [autoRotate]);

  useEffect(() => {
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);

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
          if (autoRotateRef.current && !isDraggingRef.current && !isPanningRef.current) {
            moleculeGroupRef.current.rotation.y += 0.005;
          }

          // Smooth inertia damping
          if (!isDraggingRef.current && !isPanningRef.current) {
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
        if (w <= 0 || h <= 0) return;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      };

      window.addEventListener("resize", handleResize);

      return () => {
        cancelAnimationFrame(animationFrameId);
        window.removeEventListener("resize", handleResize);
        renderer.dispose();
        sceneRef.current = null;
        cameraRef.current = null;
        rendererRef.current = null;
        moleculeGroupRef.current = null;
        atomMeshesRef.current = [];
      };
    } catch (e: any) {
      setWebGLError("WebGL is not supported on this browser or GPU.");
    }
  }, []);

  // Reset pan and position whenever structure switches to avoid showing stale offsets
  // Auto-fit camera distance to bounding radius on structure change
  useEffect(() => {
    if (moleculeGroupRef.current) {
      moleculeGroupRef.current.position.set(0, 0, 0);
      moleculeGroupRef.current.rotation.set(0, 0, 0);
      mouseVelocityRef.current = { x: 0, y: 0 };
    }
    if (cameraRef.current && structure?.atoms?.length) {
      let maxR = structure.atoms.reduce(
        (acc, a) => Math.max(acc, Math.hypot(a.x, a.y, a.z)),
        1.5
      );
      const cellCorners = getUnitCellCorners(structure.latticeVectors);
      if (cellCorners) {
        maxR = cellCorners.reduce((acc, c) => Math.max(acc, c.length()), maxR);
      }
      cameraRef.current.position.set(0, 0, Math.max(10, Math.min(40, maxR * 3.1 + 3.0)));
    }
  }, [structure?.structureId]);

  // Update molecular 3D geometry whenever structure, trajectory, or representation changes
  useEffect(() => {
    const group = moleculeGroupRef.current;
    if (!group) return;

    // Clear previous meshes from group
    while (group.children.length > 0) {
      group.remove(group.children[0]);
    }
    atomMeshesRef.current = [];

    // If Chemical Structure view is selected, the 2D overlay handles rendering
    if (representation === "2d-structure") return;

    const atomsToRender: AtomRecord[] =
      trajectoryAtoms && trajectoryAtoms.length > 0
        ? trajectoryAtoms
        : structure?.atoms || [];

    if (atomsToRender.length === 0) return;

    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();

    const isWireframe = representation === "wireframe";
    const atomSphereGeom = isWireframe
      ? new THREE.SphereGeometry(1, 8, 6)
      : new THREE.SphereGeometry(1, 32, 24);
    geometries.add(atomSphereGeom);
    const atomLookup: Record<string, { x: number; y: number; z: number }> = {};

    // 1. Render Atoms
    atomsToRender.forEach((atom) => {
      const info = getAtomInfo(atom.element);
      let scale = info.radius;
      if (representation === "stick") {
        scale = 0.22;
      } else if (isWireframe) {
        scale = 0.14;
      }

      const mat = isWireframe
        ? new THREE.MeshBasicMaterial({
            color: info.color,
            wireframe: true,
          })
        : new THREE.MeshStandardMaterial({
            color: info.color,
            roughness: 0.3,
            metalness: 0.1,
          });
      materials.add(mat);

      const sphere = new THREE.Mesh(atomSphereGeom, mat);
      sphere.scale.set(scale, scale, scale);
      sphere.position.set(atom.x, atom.y, atom.z);
      sphere.userData = { atomId: atom.atomId, atom };

      group.add(sphere);
      atomMeshesRef.current.push({ mesh: sphere, atom });
      atomLookup[atom.atomId] = { x: atom.x, y: atom.y, z: atom.z };
    });

    // 2. Render Bonds
    const bondsToRender = structure?.bonds || [];
    const bondColor = theme === "dark" ? 0xa1a1aa : 0x52525b;

    if (isWireframe) {
      // True thin line-segment wireframe bonds (clearly distinct from solid Stick cylinders)
      const linePositions: number[] = [];
      const pushSegment = (a: THREE.Vector3, b: THREE.Vector3) => {
        linePositions.push(a.x, a.y, a.z, b.x, b.y, b.z);
      };

      if (bondsToRender.length > 0) {
        bondsToRender.forEach((bond) => {
          const p1 = atomLookup[bond.atomId1];
          const p2 = atomLookup[bond.atomId2];
          if (!p1 || !p2) return;
          const v1 = new THREE.Vector3(p1.x, p1.y, p1.z);
          const v2 = new THREE.Vector3(p2.x, p2.y, p2.z);
          if (v1.distanceTo(v2) > 3.8) return;
          const direction = new THREE.Vector3().subVectors(v2, v1).normalize();
          const refAxis = Math.abs(direction.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0);
          const perp = new THREE.Vector3().crossVectors(direction, refAxis).normalize();

          if (bond.order >= 2.8) {
            [-0.1, 0, 0.1].forEach((off) =>
              pushSegment(v1.clone().addScaledVector(perp, off), v2.clone().addScaledVector(perp, off))
            );
          } else if (bond.order >= 1.8) {
            [-0.075, 0.075].forEach((off) =>
              pushSegment(v1.clone().addScaledVector(perp, off), v2.clone().addScaledVector(perp, off))
            );
          } else {
            pushSegment(v1, v2);
          }
        });
      } else if (atomsToRender.length > 1) {
        for (let i = 0; i < atomsToRender.length; i++) {
          for (let j = i + 1; j < atomsToRender.length; j++) {
            const a1 = atomsToRender[i];
            const a2 = atomsToRender[j];
            const d = Math.hypot(a1.x - a2.x, a1.y - a2.y, a1.z - a2.z);
            const r1 = getAtomInfo(a1.element).covalentRadius;
            const r2 = getAtomInfo(a2.element).covalentRadius;
            if (d > 0.4 && d <= Math.min(3.2, (r1 + r2) * 1.25)) {
              pushSegment(new THREE.Vector3(a1.x, a1.y, a1.z), new THREE.Vector3(a2.x, a2.y, a2.z));
            }
          }
        }
      }

      if (linePositions.length > 0) {
        const lineGeom = new THREE.BufferGeometry();
        lineGeom.setAttribute("position", new THREE.Float32BufferAttribute(linePositions, 3));
        geometries.add(lineGeom);
        const lineMat = new THREE.LineBasicMaterial({ color: bondColor });
        materials.add(lineMat);
        const lineSegs = new THREE.LineSegments(lineGeom, lineMat);
        lineSegs.name = "wireframe-bonds";
        group.add(lineSegs);
      }
    } else if (bondsToRender.length > 0) {
      const bondCylinderGeom = new THREE.CylinderGeometry(1, 1, 1, 16);
      geometries.add(bondCylinderGeom);
      const solidBondColor = theme === "dark" ? 0x71717a : 0xa1a1aa;

      bondsToRender.forEach((bond) => {
        const p1 = atomLookup[bond.atomId1];
        const p2 = atomLookup[bond.atomId2];
        if (!p1 || !p2) return;

        const v1 = new THREE.Vector3(p1.x, p1.y, p1.z);
        const v2 = new THREE.Vector3(p2.x, p2.y, p2.z);
        const distance = v1.distanceTo(v2);
        if (distance > 3.8) return;

        const midpoint = new THREE.Vector3().addVectors(v1, v2).multiplyScalar(0.5);
        const up = new THREE.Vector3(0, 1, 0);
        const direction = new THREE.Vector3().subVectors(v2, v1).normalize();

        const radius = representation === "stick" ? 0.14 : 0.1;
        const bondMat = new THREE.MeshStandardMaterial({
          color: solidBondColor,
          roughness: 0.4,
          metalness: 0.1,
        });
        materials.add(bondMat);

        // Double and triple bond rendering using a perpendicular vector to the bond axis
        const refAxis = Math.abs(direction.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0);
        const perp = new THREE.Vector3().crossVectors(direction, refAxis).normalize();
        if (bond.order >= 2.8) {
          const offsetMag = 0.14;
          [-1, 0, 1].forEach((sign) => {
            const cylinder = new THREE.Mesh(bondCylinderGeom, bondMat);
            cylinder.scale.set(radius * 0.6, distance, radius * 0.6);
            cylinder.position.copy(midpoint).addScaledVector(perp, sign * offsetMag);
            cylinder.quaternion.setFromUnitVectors(up, direction);
            group.add(cylinder);
          });
        } else if (bond.order >= 1.8) {
          const offsetMag = 0.095;
          [-1, 1].forEach((sign) => {
            const cylinder = new THREE.Mesh(bondCylinderGeom, bondMat);
            cylinder.scale.set(radius * 0.72, distance, radius * 0.72);
            cylinder.position.copy(midpoint).addScaledVector(perp, sign * offsetMag);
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
    } else if (atomsToRender.length > 1) {
      // Distance-based bond inference
      const bondCylinderGeom = new THREE.CylinderGeometry(0.09, 0.09, 1, 16);
      geometries.add(bondCylinderGeom);
      const bondMat = new THREE.MeshStandardMaterial({
        color: theme === "dark" ? 0x71717a : 0xa1a1aa,
        roughness: 0.4,
      });
      materials.add(bondMat);
      const up = new THREE.Vector3(0, 1, 0);

      for (let i = 0; i < atomsToRender.length; i++) {
        for (let j = i + 1; j < atomsToRender.length; j++) {
          const a1 = atomsToRender[i];
          const a2 = atomsToRender[j];
          const d = Math.hypot(a1.x - a2.x, a1.y - a2.y, a1.z - a2.z);
          const r1 = getAtomInfo(a1.element).covalentRadius;
          const r2 = getAtomInfo(a2.element).covalentRadius;
          const maxBondDist = Math.min(3.2, (r1 + r2) * 1.25);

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

    // 3. Render Unit Cell Wireframe Box (for periodic crystals)
    const cellCorners = getUnitCellCorners(structure?.latticeVectors);
    if (cellCorners) {
      const edgePairs: [number, number][] = [
        [0, 1], [2, 3], [4, 5], [6, 7],
        [0, 2], [1, 3], [4, 6], [5, 7],
        [0, 4], [1, 5], [2, 6], [3, 7],
      ];
      const linePoints: THREE.Vector3[] = [];
      edgePairs.forEach(([i, j]) => {
        linePoints.push(cellCorners[i], cellCorners[j]);
      });
      const boxGeom = new THREE.BufferGeometry().setFromPoints(linePoints);
      geometries.add(boxGeom);
      const boxMat = new THREE.LineBasicMaterial({
        color: theme === "dark" ? 0xa1a1aa : 0x52525b,
        transparent: true,
        opacity: 0.45,
        depthWrite: false,
      });
      materials.add(boxMat);
      const boxLines = new THREE.LineSegments(boxGeom, boxMat);
      boxLines.name = "unit-cell-box";
      group.add(boxLines);
    }

    return () => {
      while (group.children.length > 0) {
        group.remove(group.children[0]);
      }
      atomMeshesRef.current = [];
      geometries.forEach((geometry) => geometry.dispose());
      materials.forEach((material) => material.dispose());
    };
  }, [structure, trajectoryAtoms, representation, theme]);

  // Panning helper: modifies molecule position in 3D scene
  const panBy = useCallback((deltaX: number, deltaY: number) => {
    if (moleculeGroupRef.current) {
      moleculeGroupRef.current.position.x += deltaX;
      moleculeGroupRef.current.position.y += deltaY;
    }
  }, []);

  // Floating Pan Puck Pointer Drag Handlers
  const handlePanPuckPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    e.preventDefault();
    try {
      (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    } catch {
      // Ignore if capture fails
    }
    puckStartPosRef.current = { x: e.clientX, y: e.clientY };
    setIsPuckDragging(true);
  };

  const handlePanPuckPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isPuckDragging || !puckStartPosRef.current || !moleculeGroupRef.current) return;
    e.stopPropagation();
    e.preventDefault();
    const dx = e.clientX - puckStartPosRef.current.x;
    const dy = e.clientY - puckStartPosRef.current.y;
    // Scale factor for responsive, smooth panning
    moleculeGroupRef.current.position.x += dx * 0.025;
    moleculeGroupRef.current.position.y -= dy * 0.025;
    puckStartPosRef.current = { x: e.clientX, y: e.clientY };
  };

  const handlePanPuckPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    try {
      (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {
      // Ignore
    }
    puckStartPosRef.current = null;
    setIsPuckDragging(false);
  };

  // Canvas mouse drag and right-click pan controls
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

  const computeFitDistance = useCallback(() => {
    if (!structure?.atoms?.length) return 14;
    let maxR = structure.atoms.reduce(
      (acc, a) => Math.max(acc, Math.hypot(a.x, a.y, a.z)),
      1.5
    );
    const cellCorners = getUnitCellCorners(structure.latticeVectors);
    if (cellCorners) {
      maxR = cellCorners.reduce((acc, c) => Math.max(acc, c.length()), maxR);
    }
    return Math.max(10, Math.min(40, maxR * 3.1 + 3.0));
  }, [structure]);

  const handleWheel = (e: React.WheelEvent) => {
    if (!cameraRef.current) return;
    cameraRef.current.position.z += e.deltaY * 0.015;
    cameraRef.current.position.z = Math.max(3.5, Math.min(40, cameraRef.current.position.z));
  };

  const resetCamera = useCallback(() => {
    setZoom2D(1);
    if (cameraRef.current && moleculeGroupRef.current) {
      cameraRef.current.position.set(0, 0, computeFitDistance());
      moleculeGroupRef.current.position.set(0, 0, 0);
      moleculeGroupRef.current.rotation.set(0, 0, 0);
      mouseVelocityRef.current = { x: 0, y: 0 };
    }
  }, [computeFitDistance]);

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen().catch(() => {});
    } else {
      document.exitFullscreen().catch(() => {});
    }
  };

  // Render status indicator badge
  const renderStatusBadge = () => {
    switch (computedStatus) {
      case "loading":
        return (
          <span
            data-testid="status-indicator-loading"
            className="flex items-center space-x-1 px-2 py-0.5 rounded-full border border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-900/80 text-[10px] font-mono text-zinc-500"
          >
            <Loader2 className="w-2.5 h-2.5 animate-spin text-zinc-400" />
            <span>{t.statusLoading || "Loading..."}</span>
          </span>
        );
      case "3d_available": {
        const src = structure?.provenance?.source;
        if (representation === "2d-structure") {
          return (
            <span
              data-testid="status-indicator-2d-toggle"
              className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-zinc-200 dark:border-zinc-800 bg-zinc-100/80 dark:bg-zinc-900/80 text-[10px] font-mono text-zinc-600 dark:text-zinc-300"
            >
              <FileText className="w-2.5 h-2.5" />
              <span>2D View (3D available)</span>
            </span>
          );
        }
        const dbLabel =
          src === "cod"
            ? "3D: Experimental Crystal (COD)"
            : src === "materials_project"
              ? "3D: Crystal (Materials Project)"
              : t.status3dDatabase || "3D: Database (PubChem)";
        return (
          <span
            data-testid="status-indicator-3d-available"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-emerald-200 dark:border-emerald-900/60 bg-emerald-50/80 dark:bg-emerald-950/60 text-[10px] font-mono text-emerald-700 dark:text-emerald-300"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            <span>{dbLabel}</span>
          </span>
        );
      }
      case "3d_generated":
        return (
          <span
            data-testid="status-indicator-3d-generated"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-blue-200 dark:border-blue-900/60 bg-blue-50/80 dark:bg-blue-950/60 text-[10px] font-mono text-blue-700 dark:text-blue-300"
          >
            <Sparkles className="w-2.5 h-2.5 text-blue-500" />
            <span>
              {structure?.provenance?.source
                ? `3D: ${structure.provenance.source.toUpperCase()}`
                : t.status3dGenerated || "3D: Generated"}
            </span>
          </span>
        );
      case "2d_available":
        return (
          <span
            data-testid="status-indicator-2d-available"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-amber-200 dark:border-amber-900/60 bg-amber-50/80 dark:bg-amber-950/60 text-[10px] font-mono text-amber-700 dark:text-amber-300"
          >
            <FileText className="w-2.5 h-2.5 text-amber-500" />
            <span>{t.status2dAvailable || "2D Chemical Structure"}</span>
          </span>
        );
      case "generation_failed":
        return (
          <span
            data-testid="status-indicator-generation-failed"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-red-200 dark:border-red-900/60 bg-red-50/80 dark:bg-red-950/60 text-[10px] font-mono text-red-700 dark:text-red-300"
          >
            <AlertCircle className="w-2.5 h-2.5 text-red-500" />
            <span>{t.statusGenerationFailed || "3D Generation Failed"}</span>
          </span>
        );
      case "unsupported":
        return (
          <span
            data-testid="status-indicator-unsupported"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-purple-200 dark:border-purple-900/60 bg-purple-50/80 dark:bg-purple-950/60 text-[10px] font-mono text-purple-700 dark:text-purple-300"
          >
            <AlertTriangle className="w-2.5 h-2.5 text-purple-500" />
            <span>{t.statusUnsupported || "Unsupported Structure"}</span>
          </span>
        );
      case "identity_unresolved":
      default:
        return (
          <span
            data-testid="status-indicator-identity-unresolved"
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded-full border border-zinc-200 dark:border-zinc-800 bg-zinc-100/80 dark:bg-zinc-900/80 text-[10px] font-mono text-zinc-500"
          >
            <HelpCircle className="w-2.5 h-2.5 text-zinc-400" />
            <span>{t.statusIdentityUnresolved || "Identity Unresolved"}</span>
          </span>
        );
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
        className={`w-full h-full cursor-grab active:cursor-grabbing block ${
          representation === "2d-structure" ? "hidden" : ""
        }`}
      />

      {/* 2D Chemical Structure Representation View */}
      {representation === "2d-structure" && (
        <div
          data-testid="chemical-structure-2d-view"
          className="absolute inset-0 z-10 flex flex-col items-center justify-center p-6 bg-white dark:bg-black select-none overflow-hidden"
          onWheel={(e) => {
            e.stopPropagation();
            setZoom2D((prev) => {
              const delta = -e.deltaY * 0.0015;
              const next = Math.max(0.5, Math.min(3, prev + delta));
              return Math.round(next * 100) / 100;
            });
          }}
        >
          {sanitized2DSvg ? (
            <div className="relative w-full h-full max-w-lg max-h-[360px] flex items-center justify-center p-4 rounded-xl border border-zinc-200/60 dark:border-zinc-800/60 bg-zinc-50/50 dark:bg-zinc-950/40 text-zinc-900 dark:text-zinc-100 transition-smooth overflow-hidden">
              <div
                data-testid="chemical-structure-svg-container"
                className="w-full h-full flex items-center justify-center transition-transform duration-100 ease-out [&>svg]:max-w-full [&>svg]:max-h-full [&>svg]:w-full [&>svg]:h-full [&>svg]:object-contain"
                style={{ transform: `scale(${zoom2D})`, transformOrigin: "center center" }}
                dangerouslySetInnerHTML={{ __html: sanitized2DSvg }}
              />
            </div>
          ) : structure ? (
            <div className="flex flex-col items-center justify-center space-y-3">
              <FileText className="w-12 h-12 text-zinc-400" />
              <div className="text-center font-mono">
                <div className="text-sm font-bold text-zinc-900 dark:text-white">
                  {structure.formula || title}
                </div>
                {structure.canonicalSmiles && (
                  <div className="text-xs text-zinc-500 mt-1 max-w-sm truncate">
                    {structure.canonicalSmiles}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="text-xs font-mono text-zinc-400">
              {t.statusIdentityUnresolved || "No chemical structure loaded."}
            </div>
          )}

          {/* Chemical Details Footer */}
          {structure && (
            <div className="mt-4 flex items-center space-x-3 text-xs font-mono text-zinc-500 dark:text-zinc-400">
              {structure.formula && (
                <span className="font-bold text-zinc-800 dark:text-zinc-200">
                  {structure.formula}
                </span>
              )}
              {structure.molecularWeight && (
                <span>{structure.molecularWeight.toFixed(2)} g/mol</span>
              )}
              {structure.charge !== undefined && structure.charge !== 0 && (
                <span>Charge: {structure.charge > 0 ? `+${structure.charge}` : structure.charge}</span>
              )}
            </div>
          )}
        </div>
      )}

      {/* 2D Only Notice Banner (displays exact backend fallback reason when provided) */}
      {computedStatus === "2d_available" && (
        <div
          data-testid="notice-2d-only"
          className="absolute top-16 left-4 right-4 z-20 flex items-center justify-between px-3.5 py-2 rounded-xl bg-amber-50/90 dark:bg-amber-950/70 border border-amber-200 dark:border-amber-900/60 backdrop-blur-sm text-xs text-amber-800 dark:text-amber-200 shadow-sm"
        >
          <div className="flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 text-amber-500 flex-shrink-0" />
            <span className="font-medium">
              {structure?.validation?.warnings?.[0] ||
                t.structure2dOnlyNotice ||
                "3D structure unavailable — displaying 2D chemical structure."}
            </span>
          </div>
          {onRetry3D && (
            <button
              onClick={onRetry3D}
              className="px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-amber-200/60 dark:bg-amber-900/80 hover:bg-amber-300 dark:hover:bg-amber-800 transition-smooth text-amber-900 dark:text-amber-100 flex items-center space-x-1"
            >
              <RotateCcw className="w-3 h-3" />
              <span>{t.retry3d || "Retry 3D"}</span>
            </button>
          )}
        </div>
      )}

      {/* Periodic Crystal Unit Cell Notice (bottom-left above stamp so it never covers atoms) */}
      {computedStatus === "3d_available" &&
        representation !== "2d-structure" &&
        (structure?.provenance?.source === "cod" ||
          structure?.provenance?.source === "materials_project") && (
          <div
            data-testid="notice-crystal-unit-cell"
            className="absolute bottom-14 left-4 max-w-xl z-20 flex items-center justify-between gap-3 px-3 py-1.5 rounded-xl bg-white/95 dark:bg-zinc-950/90 border border-zinc-200 dark:border-zinc-800 backdrop-blur-sm text-[11px] leading-snug text-zinc-700 dark:text-zinc-300 shadow-sm"
          >
            <span>
              {structure.validation?.warnings?.[0] ||
                "Periodic crystal unit cell — not a single gas-phase molecule."}
            </span>
            {structure.provenance?.source_record_url && (
              <a
                href={structure.provenance.source_record_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex-shrink-0 font-mono underline hover:text-zinc-900 dark:hover:text-white"
              >
                {structure.provenance.source_record_id || "Record"}
              </a>
            )}
          </div>
        )}

      {/* Element Color Legend & Counts (visible in 3D view) */}
      {representation !== "2d-structure" && (structure?.atoms?.length || trajectoryAtoms?.length) ? (
        <div
          data-testid="element-color-legend"
          className="absolute top-16 left-4 z-10 flex flex-wrap items-center gap-1.5 pointer-events-none"
        >
          {Object.entries(
            (trajectoryAtoms && trajectoryAtoms.length > 0 ? trajectoryAtoms : structure?.atoms || []).reduce(
              (acc: Record<string, number>, a) => {
                const el = a.element;
                acc[el] = (acc[el] || 0) + 1;
                return acc;
              },
              {}
            )
          ).map(([el, count]) => (
            <span
              key={el}
              className="flex items-center space-x-1 px-2 py-0.5 rounded-full bg-white/85 dark:bg-zinc-900/80 border border-zinc-200/80 dark:border-zinc-800 text-[10px] font-mono text-zinc-700 dark:text-zinc-300"
            >
              <span
                className="w-2 h-2 rounded-full inline-block"
                style={{ backgroundColor: getAtomInfo(el).hex }}
              />
              <span>
                {el}×{count}
              </span>
            </span>
          ))}
        </div>
      ) : null}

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
      <div className="absolute top-3.5 left-4 right-4 flex items-center justify-between pointer-events-none z-10">
        <div>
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

        {/* Status Indicator Badge */}
        <div className="pointer-events-auto">{renderStatusBadge()}</div>
      </div>

      {/* Atom Hover Tooltip */}
      {hoveredAtom && representation !== "2d-structure" && (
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
            {hoveredAtom.atom.x.toFixed(2)}, {hoveredAtom.atom.y.toFixed(2)},{" "}
            {hoveredAtom.atom.z.toFixed(2)} Å
          </div>
        </div>
      )}

      {/* Inside Bottom Stamp Guide Badge */}
      <div className="absolute bottom-3.5 left-4 z-20 hidden md:flex items-center space-x-2.5 px-3 py-1.5 rounded-full border border-zinc-200/90 dark:border-zinc-800 bg-white/80 dark:bg-black/80 backdrop-blur-sm text-[10px] font-mono text-zinc-500 dark:text-zinc-400 select-none shadow-sm pointer-events-none">
        {representation === "2d-structure" ? (
          <>
            <span className="flex items-center space-x-1">
              <ZoomIn className="w-3 h-3 text-zinc-400 dark:text-zinc-500" />
              <span>{lang === "bn" ? "জুম (স্ক্রল / বাটন)" : "Zoom (Scroll / Buttons)"}</span>
            </span>
            <span className="w-1 h-1 rounded-full bg-zinc-300 dark:bg-zinc-700" />
            <span className="flex items-center space-x-1">
              <RotateCcw className="w-3 h-3 text-zinc-400 dark:text-zinc-500" />
              <span>{lang === "bn" ? "রিসেট (আইকন)" : "Reset (Icon)"}</span>
            </span>
          </>
        ) : (
          <>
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
              <span>{lang === "bn" ? "প্যান (রাইট ক্লিক / প্যাড)" : "Pan (Right Click / Pad)"}</span>
            </span>
          </>
        )}
      </div>

      {/* Floating Interactive Pan Control Widget (Bottom-Right, above controls pill) */}
      {representation !== "2d-structure" && (
        <div
          data-testid="floating-pan-control"
          className="absolute bottom-16 right-4 z-20 flex flex-col items-center p-1.5 rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white/95 dark:bg-black/90 backdrop-blur-md shadow-lg select-none"
          onMouseDown={(e) => e.stopPropagation()}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Pan Up */}
          <button
            data-testid="pan-up-button"
            type="button"
            onClick={() => panBy(0, 0.4)}
            title="Pan Up"
            className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
          >
            <ChevronUp className="w-3.5 h-3.5" />
          </button>

          {/* Middle Row: Left, Drag Puck, Right */}
          <div className="flex items-center space-x-1 my-0.5">
            <button
              data-testid="pan-left-button"
              type="button"
              onClick={() => panBy(-0.4, 0)}
              title="Pan Left"
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>

            {/* Interactive Pan Drag Puck */}
            <div
              data-testid="pan-drag-puck"
              title="Drag to Pan Scene"
              onPointerDown={handlePanPuckPointerDown}
              onPointerMove={handlePanPuckPointerMove}
              onPointerUp={handlePanPuckPointerUp}
              onPointerCancel={handlePanPuckPointerUp}
              className={`w-6 h-6 rounded-full flex items-center justify-center cursor-move transition-smooth border ${
                isPuckDragging
                  ? "bg-zinc-900 text-white dark:bg-white dark:text-black border-transparent scale-105"
                  : "bg-zinc-100 dark:bg-zinc-900 text-zinc-600 dark:text-zinc-300 border-zinc-200 dark:border-zinc-800 hover:bg-zinc-200 dark:hover:bg-zinc-800"
              }`}
            >
              <Move className="w-3 h-3" />
            </div>

            <button
              data-testid="pan-right-button"
              type="button"
              onClick={() => panBy(0.4, 0)}
              title="Pan Right"
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Pan Down */}
          <button
            data-testid="pan-down-button"
            type="button"
            onClick={() => panBy(0, -0.4)}
            title="Pan Down"
            className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
          >
            <ChevronDown className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Floating Bottom View & Camera Controls Pill */}
      <div className="absolute bottom-3.5 right-4 z-20 flex items-center space-x-1 px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white/90 dark:bg-black/90 shadow-md">
        {(["ball-and-stick", "stick", "wireframe", "2d-structure"] as RepresentationMode[]).map(
          (mode) => (
            <button
              key={mode}
              data-testid={`representation-mode-${mode}`}
              onClick={() => setRepresentation(mode)}
              className={`px-2 py-1 text-[11px] font-medium rounded-lg transition-smooth ${
                representation === mode
                  ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold"
                  : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900"
              }`}
            >
              {mode === "ball-and-stick"
                ? t.ballAndStick
                : mode === "stick"
                ? t.stick
                : mode === "wireframe"
                ? t.wireframe
                : t.chemicalStructure || "Chemical Structure"}
            </button>
          )
        )}

        <div className="w-[1px] h-3.5 bg-zinc-200 dark:bg-zinc-800 mx-1" />

        {/* Rotate Toggle */}
        {representation !== "2d-structure" && (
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
        )}

        {/* 2D Zoom In / Out Controls */}
        {representation === "2d-structure" && (
          <div className="flex items-center space-x-0.5">
            <button
              data-testid="zoom-out-2d-button"
              type="button"
              onClick={() => setZoom2D((z) => Math.max(0.5, Math.round((z - 0.2) * 10) / 10))}
              title="Zoom Out"
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span
              data-testid="zoom-level-2d-indicator"
              className="text-[10px] font-mono text-zinc-500 dark:text-zinc-400 min-w-[32px] text-center select-none"
            >
              {Math.round(zoom2D * 100)}%
            </span>
            <button
              data-testid="zoom-in-2d-button"
              type="button"
              onClick={() => setZoom2D((z) => Math.min(3, Math.round((z + 0.2) * 10) / 10))}
              title="Zoom In"
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Reset Camera & Pan */}
        <button
          data-testid="reset-view-button"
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
