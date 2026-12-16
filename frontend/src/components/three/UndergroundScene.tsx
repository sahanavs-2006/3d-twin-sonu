import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { UtilityRecord, UTILITY_CATEGORIES } from '../../types/infrastructure';

interface ExcavationBox {
  center_x: number;
  center_y: number;
  length_m: number;
  width_m: number;
  depth_m: number;
  rotation_deg: number;
}

export type CameraViewPreset = '3d' | 'top' | 'cross' | 'side';

interface UndergroundSceneProps {
  utilities: UtilityRecord[];
  selectedUtilityId?: string;
  onSelectUtility: (util: UtilityRecord) => void;
  showSurface: boolean;
  showWater: boolean;
  showDrainage: boolean;
  showElectrical: boolean;
  showGas: boolean;
  showUncertaintyEnvelopes: boolean;
  viewPreset?: CameraViewPreset;
  xrayMode?: boolean;
  depthCutoffM?: number;
  excavation?: ExcavationBox | null;
  hasConflicts?: boolean;
}

// Procedural asphalt texture for realistic road surface
function createAsphaltTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#1e2430';
  ctx.fillRect(0, 0, 512, 512);

  // Fine mineral aggregate speckle
  for (let i = 0; i < 18000; i++) {
    const x = Math.random() * 512;
    const y = Math.random() * 512;
    const v = 22 + Math.floor(Math.random() * 28);
    ctx.fillStyle = `rgb(${v},${v + 3},${v + 8})`;
    ctx.fillRect(x, y, 1.5, 1.5);
  }

  // Subtle longitudinal tire wear tracks
  const grad = ctx.createLinearGradient(0, 0, 0, 512);
  grad.addColorStop(0, 'rgba(0,0,0,0)');
  grad.addColorStop(0.25, 'rgba(10,14,22,0.22)');
  grad.addColorStop(0.5, 'rgba(0,0,0,0)');
  grad.addColorStop(0.75, 'rgba(10,14,22,0.22)');
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 512);

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 1);
  return tex;
}

// Procedural geological soil grain texture
function createSoilTexture(baseHex: string, speckHex1: string, speckHex2: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, 256, 256);

  for (let i = 0; i < 4500; i++) {
    const x = Math.random() * 256;
    const y = Math.random() * 256;
    const r = 0.8 + Math.random() * 1.8;
    ctx.fillStyle = i % 2 === 0 ? speckHex1 : speckHex2;
    ctx.globalAlpha = 0.25 + Math.random() * 0.35;
    ctx.fillRect(x, y, r, r);
  }
  ctx.globalAlpha = 1.0;

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(6, 2);
  return tex;
}

export const UndergroundScene: React.FC<UndergroundSceneProps> = ({
  utilities,
  selectedUtilityId,
  onSelectUtility,
  showSurface,
  showWater,
  showDrainage,
  showElectrical,
  showGas,
  showUncertaintyEnvelopes,
  viewPreset = '3d',
  xrayMode = false,
  depthCutoffM = 4.0,
  excavation,
  hasConflicts
}) => {
  const mountRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const utilityMeshesRef = useRef<Map<string, THREE.Group>>(new Map());
  const utilitiesRef = useRef<UtilityRecord[]>(utilities);
  useEffect(() => {
    utilitiesRef.current = utilities;
  }, [utilities]);
  const strataMatsRef = useRef<{
    asphalt?: THREE.MeshStandardMaterial;
    subBase?: THREE.MeshStandardMaterial;
    redSoil?: THREE.MeshStandardMaterial;
    bedrock?: THREE.MeshStandardMaterial;
  }>({});

  // Mouse orbit drag state
  const isDraggingRef = useRef(false);
  const previousMousePositionRef = useRef({ x: 0, y: 0 });
  const cameraAngleRef = useRef({ theta: 0.68, phi: 0.96, radius: 34 });
  const cameraTargetRef = useRef(new THREE.Vector3(0, -1.5, 0));

  // Hover state for 3D tooltip
  const [hoveredUtil, setHoveredUtil] = useState<UtilityRecord | null>(null);
  const [tooltipPos, setTooltipPos] = useState<{ x: number; y: number } | null>(null);

  const updateCameraPosition = () => {
    if (!cameraRef.current) return;
    const { theta, phi, radius } = cameraAngleRef.current;
    const target = cameraTargetRef.current;

    const x = target.x + radius * Math.sin(phi) * Math.sin(theta);
    const y = target.y + radius * Math.cos(phi);
    const z = target.z + radius * Math.sin(phi) * Math.cos(theta);

    cameraRef.current.position.set(x, y, z);
    cameraRef.current.lookAt(target);
  };

  // Switch camera view presets smoothly
  useEffect(() => {
    if (viewPreset === '3d') {
      cameraAngleRef.current = { theta: 0.68, phi: 0.96, radius: 34 };
      cameraTargetRef.current.set(0, -1.5, 0);
    } else if (viewPreset === 'top') {
      cameraAngleRef.current = { theta: 0.0, phi: 0.05, radius: 42 };
      cameraTargetRef.current.set(0, -1.5, 0);
    } else if (viewPreset === 'cross') {
      cameraAngleRef.current = { theta: Math.PI / 2, phi: 1.35, radius: 28 };
      cameraTargetRef.current.set(0, -1.8, 0);
    } else if (viewPreset === 'side') {
      cameraAngleRef.current = { theta: 0.0, phi: 1.45, radius: 32 };
      cameraTargetRef.current.set(0, -1.8, 0);
    }
    updateCameraPosition();
  }, [viewPreset]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    // 1. Scene setup with deep studio backdrop
    const scene = new THREE.Scene();
    sceneRef.current = scene;
    scene.background = new THREE.Color(0x0b1220);
    scene.fog = new THREE.FogExp2(0x0b1220, 0.0085);

    // 2. Camera setup
    const camera = new THREE.PerspectiveCamera(
      42,
      container.clientWidth / container.clientHeight,
      0.1,
      1000
    );
    cameraRef.current = camera;
    updateCameraPosition();

    // 3. Renderer with ACES Filmic tone mapping & soft shadow maps
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    rendererRef.current = renderer;
    container.appendChild(renderer.domElement);

    // 4. 3-Point Studio + Hemisphere Lighting
    const hemiLight = new THREE.HemisphereLight(0xe0f2fe, 0x1e293b, 0.95);
    scene.add(hemiLight);

    // Sun Key Light
    const sunLight = new THREE.DirectionalLight(0xfffbeb, 1.55);
    sunLight.position.set(26, 42, 22);
    sunLight.castShadow = true;
    sunLight.shadow.mapSize.width = 2048;
    sunLight.shadow.mapSize.height = 2048;
    sunLight.shadow.camera.near = 0.5;
    sunLight.shadow.camera.far = 110;
    sunLight.shadow.bias = -0.0004;
    const d = 36;
    sunLight.shadow.camera.left = -d;
    sunLight.shadow.camera.right = d;
    sunLight.shadow.camera.top = d;
    sunLight.shadow.camera.bottom = -d;
    scene.add(sunLight);

    // Cool Rim / Subsurface Fill Light so underground pipes & collars pop
    const rimLight = new THREE.DirectionalLight(0x60a5fa, 0.75);
    rimLight.position.set(-24, 10, -22);
    scene.add(rimLight);

    const underFill = new THREE.DirectionalLight(0x38bdf8, 0.45);
    underFill.position.set(0, -18, 12);
    scene.add(underFill);

    // 5. Build Stratigraphic Strata & Road Assembly
    const strataGroup = new THREE.Group();
    strataGroup.name = 'strata-group';

    const ROAD_LENGTH = 64;
    const ROAD_WIDTH = 18;
    const BLOCK_WIDTH = ROAD_WIDTH + 7.0;

    // --- A. Textured Asphalt Road Surface ---
    const asphaltTex = createAsphaltTexture();
    const asphaltGeo = new THREE.BoxGeometry(ROAD_LENGTH, 0.14, ROAD_WIDTH);
    const asphaltMat = new THREE.MeshStandardMaterial({
      map: asphaltTex,
      color: 0xffffff,
      roughness: 0.78,
      metalness: 0.12,
      transparent: true,
      opacity: xrayMode ? 0.14 : 0.94
    });
    strataMatsRef.current.asphalt = asphaltMat;
    const asphaltMesh = new THREE.Mesh(asphaltGeo, asphaltMat);
    asphaltMesh.position.y = -0.07;
    asphaltMesh.receiveShadow = true;
    strataGroup.add(asphaltMesh);

    // Road Markings: Double Yellow Centerline
    const yellowMat = new THREE.MeshBasicMaterial({ color: 0xfacc15 });
    [-0.18, 0.18].forEach(zOffset => {
      const stripGeo = new THREE.PlaneGeometry(ROAD_LENGTH - 1, 0.12);
      const strip = new THREE.Mesh(stripGeo, yellowMat);
      strip.rotation.x = -Math.PI / 2;
      strip.position.set(0, 0.012, zOffset);
      strataGroup.add(strip);
    });

    // Road Markings: Crisp Dashed White Lane Dividers
    const whiteMat = new THREE.MeshBasicMaterial({ color: 0xf1f5f9 });
    [-4.5, 4.5].forEach(zOffset => {
      for (let x = -ROAD_LENGTH / 2 + 2; x < ROAD_LENGTH / 2 - 2; x += 5) {
        const dashGeo = new THREE.PlaneGeometry(2.4, 0.12);
        const dash = new THREE.Mesh(dashGeo, whiteMat);
        dash.rotation.x = -Math.PI / 2;
        dash.position.set(x, 0.012, zOffset);
        strataGroup.add(dash);
      }
    });

    // Concrete Curbs, Sidewalk Footpaths, Manholes & Streetlights
    [-ROAD_WIDTH / 2, ROAD_WIDTH / 2].forEach((zPos, i) => {
      const sign = i === 0 ? -1 : 1;

      // Concrete Curb
      const curbGeo = new THREE.BoxGeometry(ROAD_LENGTH, 0.24, 0.35);
      const curbMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.65, metalness: 0.05 });
      const curbMesh = new THREE.Mesh(curbGeo, curbMat);
      curbMesh.position.set(0, 0.12, zPos);
      curbMesh.castShadow = true;
      curbMesh.receiveShadow = true;
      strataGroup.add(curbMesh);

      // Paved Footpath Walkway Slab
      const footGeo = new THREE.BoxGeometry(ROAD_LENGTH, 0.18, 3.5);
      const footMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 });
      const footMesh = new THREE.Mesh(footGeo, footMat);
      footMesh.position.set(0, 0.09, zPos + sign * 1.9);
      footMesh.receiveShadow = true;
      strataGroup.add(footMesh);

      // Cast-Iron Utility Access Manhole Cover + Rim on Footpath
      const coverX = -6 + i * 12;
      const coverZ = zPos + sign * 1.8;
      const rimGeo = new THREE.TorusGeometry(0.48, 0.05, 10, 24);
      const rimMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.85, roughness: 0.35 });
      const rim = new THREE.Mesh(rimGeo, rimMat);
      rim.rotation.x = Math.PI / 2;
      rim.position.set(coverX, 0.19, coverZ);
      strataGroup.add(rim);

      const manholeCoverGeo = new THREE.CylinderGeometry(0.45, 0.45, 0.05, 24);
      const manholeCoverMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.82, roughness: 0.38 });
      const cover = new THREE.Mesh(manholeCoverGeo, manholeCoverMat);
      cover.position.set(coverX, 0.20, coverZ);
      cover.castShadow = true;
      strataGroup.add(cover);

      // Architectural Streetlight Poles along Curb
      [-18, 0, 18].forEach(poleX => {
        const poleGeo = new THREE.CylinderGeometry(0.06, 0.09, 4.2, 10);
        const poleMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.8, roughness: 0.3 });
        const pole = new THREE.Mesh(poleGeo, poleMat);
        pole.position.set(poleX, 2.2, zPos + sign * 0.45);
        pole.castShadow = true;
        strataGroup.add(pole);

        const armGeo = new THREE.BoxGeometry(0.08, 0.08, 1.3);
        const arm = new THREE.Mesh(armGeo, poleMat);
        arm.position.set(poleX, 4.25, zPos - sign * 0.15);
        strataGroup.add(arm);

        const lampGeo = new THREE.BoxGeometry(0.24, 0.08, 0.42);
        const lampMat = new THREE.MeshStandardMaterial({
          color: 0xfef08a,
          emissive: 0xfde047,
          emissiveIntensity: 0.9
        });
        const lamp = new THREE.Mesh(lampGeo, lampMat);
        lamp.position.set(poleX, 4.20, zPos - sign * 0.7);
        strataGroup.add(lamp);
      });
    });

    // --- A2. Urban City Skyline & Trees along North Sidewalk (Panel 1 Context) ---
    const buildingSpecs = [
      { x: -24, w: 8, h: 11, d: 7, col: 0x334155 },
      { x: -13, w: 7, h: 16, d: 6.5, col: 0x1e293b },
      { x: -2, w: 9, h: 9.5, d: 7, col: 0x475569 },
      { x: 10, w: 7.5, h: 14, d: 6.5, col: 0x1e293b },
      { x: 22, w: 8.5, h: 12, d: 7, col: 0x334155 }
    ];
    buildingSpecs.forEach(b => {
      const bGeo = new THREE.BoxGeometry(b.w, b.h, b.d);
      const bMat = new THREE.MeshStandardMaterial({
        color: b.col,
        roughness: 0.5,
        metalness: 0.25,
        transparent: true,
        opacity: 0.72
      });
      const bMesh = new THREE.Mesh(bGeo, bMat);
      bMesh.position.set(b.x, b.h / 2 + 0.15, -(ROAD_WIDTH / 2 + 7.2));
      bMesh.castShadow = true;
      bMesh.receiveShadow = true;
      strataGroup.add(bMesh);

      const bEdge = new THREE.LineSegments(
        new THREE.EdgesGeometry(bGeo),
        new THREE.LineBasicMaterial({ color: 0x64748b, transparent: true, opacity: 0.5 })
      );
      bEdge.position.copy(bMesh.position);
      strataGroup.add(bEdge);
    });

    [-20, -8, 4, 16, 27].forEach(tx => {
      const trunk = new THREE.Mesh(
        new THREE.CylinderGeometry(0.14, 0.18, 1.4, 8),
        new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.9 })
      );
      trunk.position.set(tx, 0.85, -(ROAD_WIDTH / 2 + 3.0));
      strataGroup.add(trunk);

      const canopy = new THREE.Mesh(
        new THREE.SphereGeometry(0.95, 10, 10),
        new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.85 })
      );
      canopy.position.set(tx, 2.0, -(ROAD_WIDTH / 2 + 3.0));
      canopy.castShadow = true;
      strataGroup.add(canopy);
    });

    // --- B. Stratigraphic Subsurface Geological Layers (Cutaway Block) ---
    // Layer 1: Compacted Sub-Base Aggregate (-0.14m to -0.55m)
    const subBaseTex = createSoilTexture('#78716c', '#a8a29e', '#57534e');
    const subBaseGeo = new THREE.BoxGeometry(ROAD_LENGTH, 0.41, BLOCK_WIDTH);
    const subBaseMat = new THREE.MeshStandardMaterial({
      map: subBaseTex,
      roughness: 0.92,
      transparent: true,
      opacity: xrayMode ? 0.04 : 0.20,
      depthWrite: false
    });
    strataMatsRef.current.subBase = subBaseMat;
    const subBase = new THREE.Mesh(subBaseGeo, subBaseMat);
    subBase.position.set(0, -0.345, 0);
    strataGroup.add(subBase);

    // Layer 2: Bengaluru Red Sandy Loam Soil Layer (-0.55m to -2.10m)
    const redSoilTex = createSoilTexture('#8b3a20', '#b45309', '#5c2210');
    const redSoilGeo = new THREE.BoxGeometry(ROAD_LENGTH, 1.55, BLOCK_WIDTH);
    const redSoilMat = new THREE.MeshStandardMaterial({
      map: redSoilTex,
      roughness: 0.95,
      transparent: true,
      opacity: xrayMode ? 0.06 : 0.24,
      depthWrite: false
    });
    strataMatsRef.current.redSoil = redSoilMat;
    const redSoil = new THREE.Mesh(redSoilGeo, redSoilMat);
    redSoil.position.set(0, -1.325, 0);
    strataGroup.add(redSoil);

    // Layer 3: Weathered Granitic Gneiss Bedrock Horizon (-2.10m to -4.50m)
    const bedrockTex = createSoilTexture('#292524', '#44403c', '#1c1917');
    const bedrockGeo = new THREE.BoxGeometry(ROAD_LENGTH, 2.4, BLOCK_WIDTH);
    const bedrockMat = new THREE.MeshStandardMaterial({
      map: bedrockTex,
      roughness: 0.98,
      transparent: true,
      opacity: xrayMode ? 0.04 : 0.28,
      depthWrite: false
    });
    strataMatsRef.current.bedrock = bedrockMat;
    const bedrock = new THREE.Mesh(bedrockGeo, bedrockMat);
    bedrock.position.set(0, -3.3, 0);
    strataGroup.add(bedrock);

    // Crisp CAD Cutaway Bounding Frame
    const blockOutlineGeo = new THREE.EdgesGeometry(
      new THREE.BoxGeometry(ROAD_LENGTH, 4.5, BLOCK_WIDTH)
    );
    const blockOutlineMat = new THREE.LineBasicMaterial({
      color: 0x334155,
      transparent: true,
      opacity: 0.55
    });
    const blockOutline = new THREE.LineSegments(blockOutlineGeo, blockOutlineMat);
    blockOutline.position.set(0, -2.25, 0);
    strataGroup.add(blockOutline);

    // --- C. Depth Horizon Reference Grid & Corner Scale Posts ---
    [-1.0, -2.0, -3.0, -4.0].forEach(depth => {
      const depthHelper = new THREE.GridHelper(ROAD_LENGTH, 16, 0x1e3a5f, 0x172033);
      depthHelper.position.set(0, depth, 0);
      if (depthHelper.material instanceof THREE.Material) {
        depthHelper.material.transparent = true;
        depthHelper.material.opacity = 0.35;
      }
      strataGroup.add(depthHelper);
    });

    [
      { x: -ROAD_LENGTH / 2, z: -BLOCK_WIDTH / 2 },
      { x: ROAD_LENGTH / 2, z: -BLOCK_WIDTH / 2 },
      { x: -ROAD_LENGTH / 2, z: BLOCK_WIDTH / 2 },
      { x: ROAD_LENGTH / 2, z: BLOCK_WIDTH / 2 }
    ].forEach(pos => {
      const postGeo = new THREE.CylinderGeometry(0.06, 0.06, 4.5, 10);
      const postMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, metalness: 0.5, roughness: 0.4 });
      const post = new THREE.Mesh(postGeo, postMat);
      post.position.set(pos.x, -2.25, pos.z);
      strataGroup.add(post);

      // Metric depth ring markers at -1m, -2m, -3m, -4m
      [-1, -2, -3, -4].forEach(dMark => {
        const tickGeo = new THREE.CylinderGeometry(0.11, 0.11, 0.04, 12);
        const tickMat = new THREE.MeshBasicMaterial({ color: 0x7dd3fc });
        const tick = new THREE.Mesh(tickGeo, tickMat);
        tick.position.set(pos.x, dMark, pos.z);
        strataGroup.add(tick);
      });
    });

    scene.add(strataGroup);

    // 6. Smooth Animation Loop
    const clock = new THREE.Clock();
    const animate = () => {
      animFrameRef.current = requestAnimationFrame(animate);
      const elapsedTime = clock.getElapsedTime();

      utilityMeshesRef.current.forEach((group) => {
        const halo = group.getObjectByName('selection-halo');
        if (halo && halo instanceof THREE.Mesh && halo.material instanceof THREE.MeshBasicMaterial) {
          halo.material.opacity = 0.25 + 0.18 * Math.sin(elapsedTime * 3.2);
        }
      });

      renderer.render(scene, camera);
    };
    animate();

    // Resize Handler
    const handleResize = () => {
      if (!container || !camera || !renderer) return;
      camera.aspect = container.clientWidth / container.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(container.clientWidth, container.clientHeight);
    };
    window.addEventListener('resize', handleResize);

    // Orbit Interaction
    const onMouseDown = (e: MouseEvent) => {
      isDraggingRef.current = true;
      previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
    };

    const onMouseMove = (e: MouseEvent) => {
      if (!isDraggingRef.current) {
        const rect = container.getBoundingClientRect();
        const mouse = new THREE.Vector2(
          ((e.clientX - rect.left) / rect.width) * 2 - 1,
          -((e.clientY - rect.top) / rect.height) * 2 + 1
        );
        const raycaster = new THREE.Raycaster();
        raycaster.setFromCamera(mouse, camera);

        const meshes: THREE.Object3D[] = [];
        utilityMeshesRef.current.forEach(group => {
          group.traverse(child => {
            if (child instanceof THREE.Mesh && child.userData.utilityId) {
              meshes.push(child);
            }
          });
        });

        const intersects = raycaster.intersectObjects(meshes, false);
        if (intersects.length > 0) {
          const uId = intersects[0].object.userData.utilityId;
          const found = utilitiesRef.current.find(u => u.id === uId);
          if (found) {
            setHoveredUtil(found);
            setTooltipPos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
          }
        } else {
          setHoveredUtil(null);
          setTooltipPos(null);
        }
        return;
      }

      const deltaX = e.clientX - previousMousePositionRef.current.x;
      const deltaY = e.clientY - previousMousePositionRef.current.y;

      cameraAngleRef.current.theta += deltaX * 0.007;
      cameraAngleRef.current.phi = Math.max(
        0.05,
        Math.min(Math.PI / 2 - 0.02, cameraAngleRef.current.phi - deltaY * 0.007)
      );

      previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
      updateCameraPosition();
    };

    const onMouseUp = () => {
      isDraggingRef.current = false;
    };

    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      cameraAngleRef.current.radius = Math.max(
        6,
        Math.min(180, cameraAngleRef.current.radius + e.deltaY * 0.04)
      );
      updateCameraPosition();
    };

    const onClick = (e: MouseEvent) => {
      const rect = container.getBoundingClientRect();
      const mouse = new THREE.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        -((e.clientY - rect.top) / rect.height) * 2 + 1
      );
      const raycaster = new THREE.Raycaster();
      raycaster.setFromCamera(mouse, camera);

      const meshes: THREE.Object3D[] = [];
      utilityMeshesRef.current.forEach(group => {
        group.traverse(child => {
          if (child instanceof THREE.Mesh && child.userData.utilityId) {
            meshes.push(child);
          }
        });
      });

      const intersects = raycaster.intersectObjects(meshes, false);
      if (intersects.length > 0) {
        const uId = intersects[0].object.userData.utilityId;
        const found = utilitiesRef.current.find(u => u.id === uId);
        if (found) onSelectUtility(found);
      }
    };

    container.addEventListener('mousedown', onMouseDown);
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    container.addEventListener('wheel', onWheel, { passive: false });
    container.addEventListener('click', onClick);

    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      window.removeEventListener('resize', handleResize);
      container.removeEventListener('mousedown', onMouseDown);
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
      container.removeEventListener('wheel', onWheel);
      container.removeEventListener('click', onClick);
      asphaltTex.dispose();
      subBaseTex.dispose();
      redSoilTex.dispose();
      bedrockTex.dispose();
      renderer.dispose();
      if (container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  // Update Surface visibility & X-Ray opacity dynamically
  useEffect(() => {
    if (!sceneRef.current) return;
    const strata = sceneRef.current.getObjectByName('strata-group');
    const isCustomRoute = utilities.some(u => u.corridor_id === 'blr-custom-route');
    if (strata) strata.visible = showSurface && !isCustomRoute;

    const mats = strataMatsRef.current;
    if (mats.asphalt) mats.asphalt.opacity = xrayMode ? 0.14 : 0.94;
    if (mats.subBase) mats.subBase.opacity = xrayMode ? 0.04 : 0.20;
    if (mats.redSoil) mats.redSoil.opacity = xrayMode ? 0.06 : 0.24;
    if (mats.bedrock) mats.bedrock.opacity = xrayMode ? 0.04 : 0.28;
  }, [showSurface, xrayMode]);

  // Re-render High-Fidelity Utility Models & Uncertainty Envelopes
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;

    utilityMeshesRef.current.forEach(group => {
      scene.remove(group);
      group.traverse(child => {
        if (child instanceof THREE.Mesh) {
          child.geometry.dispose();
          if (Array.isArray(child.material)) child.material.forEach(m => m.dispose());
          else child.material.dispose();
        }
      });
    });
    utilityMeshesRef.current.clear();

    const activeUtilities = utilities.filter(u => {
      if (u.category === 'water' && !showWater) return false;
      if (u.category === 'drainage' && !showDrainage) return false;
      if (u.category === 'electrical' && !showElectrical) return false;
      if (u.category === 'gas' && !showGas) return false;
      if (u.nominal_depth_m > depthCutoffM) return false;
      return true;
    });

    const denseMode = activeUtilities.length > 35;
    const isCustomRoute = activeUtilities.some(u => u.corridor_id === 'blr-custom-route');
    const tubeSegs = denseMode ? 10 : 64;
    const radSegs = denseMode ? 10 : 24;
    const depthExaggeration = isCustomRoute ? 3.0 : 1.0;

    // Dynamically adjust cutaway grid/strata visibility for wide city routes
    const oldWideGrid = scene.getObjectByName('wide-route-strata');
    if (oldWideGrid) scene.remove(oldWideGrid);

    const stdStrata = scene.getObjectByName('strata-group');
    if (stdStrata) {
      stdStrata.visible = showSurface && !isCustomRoute;
    }

    if (isCustomRoute && showSurface) {
      const wideGroup = new THREE.Group();
      wideGroup.name = 'wide-route-strata';

      // Translucent surface plane (0m) + 140m metric grid
      const surfGeo = new THREE.PlaneGeometry(140, 140);
      const surfMat = new THREE.MeshStandardMaterial({
        color: 0x1e293b,
        roughness: 0.85,
        transparent: true,
        opacity: xrayMode ? 0.08 : 0.32,
        depthWrite: false,
        side: THREE.DoubleSide
      });
      const surf = new THREE.Mesh(surfGeo, surfMat);
      surf.rotation.x = -Math.PI / 2;
      surf.position.y = 0.05;
      wideGroup.add(surf);

      const gridTop = new THREE.GridHelper(140, 28, 0x3b82f6, 0x1e293b);
      gridTop.position.y = 0.06;
      if (gridTop.material instanceof THREE.Material) {
        gridTop.material.transparent = true;
        gridTop.material.opacity = 0.35;
      }
      wideGroup.add(gridTop);

      // Deep bedrock reference plane (-9.5m)
      const baseGrid = new THREE.GridHelper(140, 28, 0x0ea5e9, 0x0f172a);
      baseGrid.position.y = -9.5;
      if (baseGrid.material instanceof THREE.Material) {
        baseGrid.material.transparent = true;
        baseGrid.material.opacity = 0.28;
      }
      wideGroup.add(baseGrid);

      // Subtle cutaway rim box
      const boxEdge = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(140, 9.6, 140)),
        new THREE.LineBasicMaterial({ color: 0x334155, transparent: true, opacity: 0.55 })
      );
      boxEdge.position.y = -4.75;
      wideGroup.add(boxEdge);

      scene.add(wideGroup);
    }

    // Auto-fit camera for wide city-route corridors at dramatic 3D perspective angle
    if (isCustomRoute && cameraAngleRef.current.radius < 50) {
      cameraAngleRef.current = { theta: 0.48, phi: 1.08, radius: 58 };
      cameraTargetRef.current.set(0, -3.5, 0);
      updateCameraPosition();
    }

    activeUtilities.forEach((util, utilIdx) => {
      const uGroup = new THREE.Group();
      uGroup.userData = { utilityId: util.id };
      const catMeta = UTILITY_CATEGORIES[util.category] || UTILITY_CATEGORIES.water;
      const isSelected = util.id === selectedUtilityId;

      const path = util.path_3d;
      if (path && path.length >= 2) {
        const points = path.map(p => new THREE.Vector3(p.x, p.z * depthExaggeration, p.y));
        const curve = new THREE.CatmullRomCurve3(points);
        const radius = denseMode
          ? Math.max(0.22, Math.min(0.36, (util.diameter_mm / 1000.0) * 0.65))
          : Math.max((util.diameter_mm / 1000.0) / 2.0, 0.09);

        // --- 1. Primary PBR Solid Pipe Tube ---
        const pipeGeo = new THREE.TubeGeometry(curve, tubeSegs, radius, radSegs, false);
        const pipeMat = new THREE.MeshStandardMaterial({
          color: isSelected ? 0xf8fafc : catMeta.threeColor,
          roughness: util.category === 'drainage' ? 0.55 : 0.22,
          metalness: util.category === 'water' || util.category === 'gas' ? 0.62 : 0.28,
          emissive: isSelected ? 0x3b82f6 : catMeta.threeColor,
          emissiveIntensity: isSelected ? 0.55 : 0.28
        });
        const pipeMesh = new THREE.Mesh(pipeGeo, pipeMat);
        pipeMesh.castShadow = !denseMode;
        pipeMesh.receiveShadow = !denseMode;
        pipeMesh.userData = { utilityId: util.id };
        uGroup.add(pipeMesh);

        // --- 2. Selection Highlight Halo (only for selected pipe) ---
        if (isSelected) {
          const haloGeo = new THREE.TubeGeometry(curve, 32, radius * 1.45, 16, false);
          const haloMat = new THREE.MeshBasicMaterial({
            color: 0x60a5fa,
            transparent: true,
            opacity: 0.32,
            depthWrite: false
          });
          const haloMesh = new THREE.Mesh(haloGeo, haloMat);
          haloMesh.name = 'selection-halo';
          uGroup.add(haloMesh);
        }

        // --- 3. Flanged Pipe Collars / Joint Rings (detailed mode or selected) ---
        if (!denseMode || isSelected) {
          const numJoints = 6;
          for (let j = 0; j <= numJoints; j++) {
            const t = j / numJoints;
            const pos = curve.getPointAt(t);
            const tangent = curve.getTangentAt(t);

            const collarGeo = new THREE.CylinderGeometry(radius * 1.32, radius * 1.32, 0.16, 20);
            const collarMat = new THREE.MeshStandardMaterial({
              color: 0x475569,
              metalness: 0.88,
              roughness: 0.22
            });
            const collarMesh = new THREE.Mesh(collarGeo, collarMat);
            collarMesh.position.copy(pos);
            collarMesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent);
            collarMesh.castShadow = true;
            uGroup.add(collarMesh);
          }

          // --- 4. Valve Assembly on Water & Gas Mains ---
          if (util.category === 'water' || util.category === 'gas') {
            const midPt = curve.getPointAt(0.5);
            const stemGeo = new THREE.CylinderGeometry(0.04, 0.04, 0.45, 12);
            const stemMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.9, roughness: 0.2 });
            const stem = new THREE.Mesh(stemGeo, stemMat);
            stem.position.set(midPt.x, midPt.y + radius + 0.22, midPt.z);
            uGroup.add(stem);

            const wheelGeo = new THREE.TorusGeometry(0.18, 0.03, 10, 20);
            const wheelMat = new THREE.MeshStandardMaterial({
              color: util.category === 'gas' ? 0xf59e0b : 0xef4444,
              metalness: 0.6,
              roughness: 0.35
            });
            const wheel = new THREE.Mesh(wheelGeo, wheelMat);
            wheel.rotation.x = Math.PI / 2;
            wheel.position.set(midPt.x, midPt.y + radius + 0.45, midPt.z);
            uGroup.add(wheel);
          }

          // --- 5. Gas Warning Tape (300mm above gas pipe) ---
          if (util.category === 'gas') {
            const tapePoints = points.map(pt => new THREE.Vector3(pt.x, pt.y + 0.35, pt.z));
            const tapeCurve = new THREE.CatmullRomCurve3(tapePoints);
            const tapeGeo = new THREE.TubeGeometry(tapeCurve, 24, 0.035, 6, false);
            const tapeMat = new THREE.MeshStandardMaterial({
              color: 0xfacc15,
              emissive: 0xeab308,
              emissiveIntensity: 0.35
            });
            uGroup.add(new THREE.Mesh(tapeGeo, tapeMat));
          }

          // --- 6. Concrete Warning Protective Tiles for 11kV Electrical Cable ---
          if (util.category === 'electrical') {
            const tileCurve = new THREE.CatmullRomCurve3(
              points.map(pt => new THREE.Vector3(pt.x, pt.y + 0.18, pt.z))
            );
            for (let k = 0; k < 6; k++) {
              const pt = tileCurve.getPointAt(k / 5);
              const tileGeo = new THREE.BoxGeometry(1.1, 0.05, 0.42);
              const tileMat = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.75 });
              const tileMesh = new THREE.Mesh(tileGeo, tileMat);
              tileMesh.position.copy(pt);
              tileMesh.castShadow = true;
              uGroup.add(tileMesh);
            }
          }

          // --- 7. Vertical Concrete Manhole Chambers for Drainage / Sewer Mains ---
          if (util.category === 'drainage') {
            points.forEach((pt, idx) => {
              if (idx === 0 || idx === Math.floor(points.length / 2) || idx === points.length - 1) {
                const shaftHeight = Math.abs(pt.y);
                const shaftGeo = new THREE.CylinderGeometry(0.52, 0.62, shaftHeight, 20);
                const shaftMat = new THREE.MeshStandardMaterial({
                  color: 0x64748b,
                  roughness: 0.85,
                  metalness: 0.1,
                  transparent: true,
                  opacity: 0.88
                });
                const shaft = new THREE.Mesh(shaftGeo, shaftMat);
                shaft.position.set(pt.x, pt.y / 2.0, pt.z);
                shaft.castShadow = true;
                uGroup.add(shaft);
              }
            });
          }
        }

        // --- 7b. Periodic Vertical Manhole Drop Shafts in Dense City-Route Mode ---
        if (denseMode && util.category === 'drainage' && utilIdx % 16 === 0) {
          const midPt = curve.getPointAt(0.5);
          const shaftH = Math.abs(midPt.y);
          const shaftGeo = new THREE.CylinderGeometry(0.32, 0.38, shaftH, 12);
          const shaftMat = new THREE.MeshStandardMaterial({
            color: 0x94a3b8,
            roughness: 0.75,
            metalness: 0.2,
            transparent: true,
            opacity: 0.72
          });
          const shaft = new THREE.Mesh(shaftGeo, shaftMat);
          shaft.position.set(midPt.x, midPt.y / 2.0, midPt.z);
          uGroup.add(shaft);
        }

        // --- 8. Smooth 95% Volumetric Gaussian Uncertainty Envelope ---
        // In dense mode (>35 pipes), only show the uncertainty envelope on the selected pipe to avoid visual fog
        if (showUncertaintyEnvelopes && (!denseMode || isSelected)) {
          const uncRadius = Math.max(radius + 0.14, radius + (util.horizontal_uncertainty_m * 1.15));

          const envGeo = new THREE.TubeGeometry(curve, denseMode ? 8 : 48, uncRadius, denseMode ? 8 : 20, false);
          const envMat = new THREE.MeshStandardMaterial({
            color: catMeta.threeColor,
            transparent: true,
            opacity: denseMode ? 0.10 : 0.14,
            roughness: 0.6,
            depthWrite: false,
            side: THREE.DoubleSide
          });
          const envMesh = new THREE.Mesh(envGeo, envMat);
          envMesh.userData = { utilityId: util.id };
          uGroup.add(envMesh);

          if (!denseMode || isSelected) {
            for (let rIdx = 1; rIdx < 6; rIdx++) {
              const t = rIdx / 6;
              const pos = curve.getPointAt(t);
              const tangent = curve.getTangentAt(t);
              const ringGeo = new THREE.TorusGeometry(uncRadius, 0.015, 8, 28);
              const ringMat = new THREE.MeshBasicMaterial({
                color: catMeta.threeColor,
                transparent: true,
                opacity: 0.45
              });
              const ring = new THREE.Mesh(ringGeo, ringMat);
              ring.position.copy(pos);
              ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), tangent);
              uGroup.add(ring);
            }
          }
        }
      }

      scene.add(uGroup);
      utilityMeshesRef.current.set(util.id, uGroup);
    });

    // --- 9. Automatic 3D Crossing Conflict Cubes (Panel 3 Style) ---
    const oldConflicts = scene.getObjectByName('auto-conflict-cubes');
    if (oldConflicts) scene.remove(oldConflicts);

    const conflictGroup = new THREE.Group();
    conflictGroup.name = 'auto-conflict-cubes';
    const samplePipes = activeUtilities.slice(0, 140);
    let cubesPlaced = 0;

    for (let i = 0; i < samplePipes.length && cubesPlaced < 6; i++) {
      const u1 = samplePipes[i];
      if (!u1.path_3d || u1.path_3d.length < 2) continue;
      const m1 = new THREE.Vector3(
        0.5 * (u1.path_3d[0].x + u1.path_3d[1].x),
        0.5 * (u1.path_3d[0].z + u1.path_3d[1].z),
        0.5 * (u1.path_3d[0].y + u1.path_3d[1].y)
      );
      for (let j = i + 1; j < samplePipes.length && cubesPlaced < 6; j++) {
        const u2 = samplePipes[j];
        if (u1.category === u2.category || !u2.path_3d || u2.path_3d.length < 2) continue;
        const m2 = new THREE.Vector3(
          0.5 * (u2.path_3d[0].x + u2.path_3d[1].x),
          0.5 * (u2.path_3d[0].z + u2.path_3d[1].z),
          0.5 * (u2.path_3d[0].y + u2.path_3d[1].y)
        );
        if (m1.distanceTo(m2) < 1.35) {
          const mid = m1.clone().add(m2).multiplyScalar(0.5);
          const cubeGeo = new THREE.BoxGeometry(0.95, 0.95, 0.95);
          const cubeMat = new THREE.MeshBasicMaterial({
            color: 0xef4444,
            transparent: true,
            opacity: 0.28,
            depthWrite: false
          });
          const cube = new THREE.Mesh(cubeGeo, cubeMat);
          cube.position.copy(mid);
          conflictGroup.add(cube);

          const edge = new THREE.LineSegments(
            new THREE.EdgesGeometry(cubeGeo),
            new THREE.LineBasicMaterial({ color: 0xfca5a5 })
          );
          edge.position.copy(mid);
          conflictGroup.add(edge);
          cubesPlaced++;
        }
      }
    }
    if (cubesPlaced > 0) scene.add(conflictGroup);
  }, [utilities, selectedUtilityId, showWater, showDrainage, showElectrical, showGas, showUncertaintyEnvelopes, depthCutoffM, showSurface, xrayMode]);

  // Render Excavation Prism Trench
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;

    const existingExc = scene.getObjectByName('excavation-prism');
    if (existingExc) scene.remove(existingExc);

    if (excavation) {
      const excGroup = new THREE.Group();
      excGroup.name = 'excavation-prism';
      excGroup.position.set(excavation.center_x, 0, excavation.center_y);
      excGroup.rotation.y = -THREE.MathUtils.degToRad(excavation.rotation_deg);

      const trenchL = excavation.length_m;
      const trenchW = excavation.width_m;
      const trenchD = excavation.depth_m;

      const trenchGeo = new THREE.BoxGeometry(trenchL, trenchD, trenchW);
      const trenchMat = new THREE.MeshStandardMaterial({
        color: hasConflicts ? 0xef4444 : 0xf59e0b,
        transparent: true,
        opacity: 0.45,
        roughness: 0.25,
        emissive: hasConflicts ? 0xef4444 : 0xf59e0b,
        emissiveIntensity: 0.25,
        depthWrite: false,
        side: THREE.DoubleSide
      });
      const trenchMesh = new THREE.Mesh(trenchGeo, trenchMat);
      trenchMesh.position.set(0, -trenchD / 2.0, 0);
      excGroup.add(trenchMesh);

      const edgeGeo = new THREE.EdgesGeometry(trenchGeo);
      const edgeMat = new THREE.LineBasicMaterial({
        color: hasConflicts ? 0xfca5a5 : 0xfde047
      });
      const wireframe = new THREE.LineSegments(edgeGeo, edgeMat);
      wireframe.position.copy(trenchMesh.position);
      excGroup.add(wireframe);

      [
        { x: -trenchL / 2, z: -trenchW / 2 },
        { x: trenchL / 2, z: -trenchW / 2 },
        { x: -trenchL / 2, z: trenchW / 2 },
        { x: trenchL / 2, z: trenchW / 2 }
      ].forEach(corner => {
        const coneGeo = new THREE.ConeGeometry(0.24, 0.75, 16);
        const coneMat = new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.35 });
        const cone = new THREE.Mesh(coneGeo, coneMat);
        cone.position.set(corner.x, 0.38, corner.z);
        cone.castShadow = true;
        excGroup.add(cone);
      });

      // --- Stepped Excavation Risk Heatmap Zones (Panel 4 Style) ---
      const heatmapRings = [
        { scale: 1.15, color: 0xef4444, opacity: 0.36, y: 0.04 },
        { scale: 1.55, color: 0xf97316, opacity: 0.24, y: 0.032 },
        { scale: 2.05, color: 0xfacc15, opacity: 0.16, y: 0.024 },
        { scale: 2.60, color: 0x22c55e, opacity: 0.10, y: 0.016 }
      ];
      heatmapRings.forEach(ring => {
        const hGeo = new THREE.PlaneGeometry(trenchL * ring.scale, trenchW * ring.scale);
        const hMat = new THREE.MeshBasicMaterial({
          color: ring.color,
          transparent: true,
          opacity: ring.opacity,
          depthWrite: false,
          side: THREE.DoubleSide
        });
        const hMesh = new THREE.Mesh(hGeo, hMat);
        hMesh.rotation.x = -Math.PI / 2;
        hMesh.position.set(0, ring.y, 0);
        excGroup.add(hMesh);
      });

      scene.add(excGroup);
    }
  }, [excavation, hasConflicts]);

  return (
    <div className="relative w-full h-full bg-[#0b1220] select-none overflow-hidden">
      <div ref={mountRef} className="w-full h-full cursor-grab active:cursor-grabbing" />

      {/* 3D Viewport Controls Hint */}
      <div className="absolute top-3 left-3 bg-slate-900/85 backdrop-blur-sm border border-slate-700/80 rounded-lg px-3 py-2 text-xs text-slate-300 shadow-md pointer-events-none">
        <div className="font-semibold text-white">Subsurface 3D Cutaway</div>
        <div className="text-[11px] text-slate-400 mt-0.5">
          Drag: Orbit • Scroll: Zoom • Click Pipe: Inspect
        </div>
      </div>

      {/* Interactive Hover 3D Tooltip */}
      {hoveredUtil && tooltipPos && (
        <div
          style={{ left: `${tooltipPos.x + 15}px`, top: `${tooltipPos.y + 15}px` }}
          className="absolute z-30 pointer-events-none bg-slate-900/95 backdrop-blur-sm border border-slate-700 rounded-lg p-3 shadow-xl text-xs text-slate-200 space-y-1"
        >
          <div className="font-semibold text-white flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: UTILITY_CATEGORIES[hoveredUtil.category]?.hexColor }}></span>
            <span>{hoveredUtil.utility_code} — {hoveredUtil.category_name}</span>
          </div>
          <div className="text-[11px] text-slate-300">
            Nominal Depth: <span className="font-mono text-emerald-400 font-semibold">{hoveredUtil.nominal_depth_m.toFixed(2)}m</span> ({hoveredUtil.depth_measurement_status})
          </div>
          <div className="text-[11px] text-slate-300">
            ASCE Level: <span className="font-semibold text-blue-400">{hoveredUtil.asce_quality_level}</span> • Confidence: <span className="font-semibold text-white">{(hoveredUtil.confidence_score * 100).toFixed(0)}%</span>
          </div>
          <div className="text-[10px] text-slate-400">
            95% Envelope: ±{hoveredUtil.horizontal_uncertainty_m}m Horiz / ±{hoveredUtil.vertical_uncertainty_m}m Depth
          </div>
        </div>
      )}

      {/* Geological Strata Legend */}
      <div className="absolute bottom-3 left-3 bg-slate-900/85 backdrop-blur-sm border border-slate-700/80 rounded-lg px-3.5 py-2 text-[11px] font-mono text-slate-300 shadow-md flex items-center gap-4 pointer-events-none">
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-xs bg-slate-700 border border-slate-500"></span>
          <span>Asphalt (0.0m)</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-xs bg-[#8b3a20]"></span>
          <span>Red Loam (-0.5m to -2.1m)</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-xs bg-[#292524] border border-slate-600"></span>
          <span>Granite Bedrock (-2.1m to -4.5m)</span>
        </div>
      </div>
    </div>
  );
};
