/*
 * Rebuild from the repository root with Bun 1.4.4 in a temporary directory.
 *
 *   vendor="$PWD/ralphy/panel/static/vendor"
 *   work=$(mktemp -d)
 *   cp tools/model-preview.js "$work/"
 *   (cd "$work" && echo '{"dependencies":{"three":"0.187.0"}}' > package.json &&
 *     bun install --ignore-scripts --no-save &&
 *     bun build model-preview.js --target=browser --format=esm --minify \
 *       --banner='// Three.js 0.187.0 | MIT, see LICENSE-three.txt | Source: tools/model-preview.js' \
 *       --outfile=bundle.js &&
 *     sed 's/[[:blank:]]*$//' bundle.js > "$vendor/model-preview.js" &&
 *     cp node_modules/three/LICENSE "$vendor/LICENSE-three.txt")
 */
import {
  Box3, DirectionalLight, LoadingManager, NeutralToneMapping, PerspectiveCamera,
  PMREMGenerator, Scene, Vector3, WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

function release(scenes) {
  const resources = new Set();
  for (const scene of scenes) scene.traverse((object) => {
    if (object.geometry) resources.add(object.geometry);
    if (object.skeleton) resources.add(object.skeleton);
    if (object.isInstancedMesh) resources.add(object);
    for (const material of [].concat(object.material || [])) {
      resources.add(material);
      for (const value of Object.values(material)) if (value?.isTexture) resources.add(value);
    }
  });
  for (const resource of resources) {
    if (resource.isTexture) resource.image?.close?.();
    resource.dispose();
  }
}

const views = { default: [0.42, 0.23, 1], front: [0, 0, 1], side: [1, 0, 0], top: [0, 1, 1e-6] };

function inspect(gltf) {
  const parts = [], materials = new Set(), measured = new Set();
  let source;
  const stats = { triangles: 0, meshes: 0, points: 0, animations: gltf.animations.length };
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverseVisible((object) => {
    if (object.isCamera && (!source || object.name.startsWith("RalphyActiveCamera"))) source = object;
    const geometry = object.geometry;
    if (!geometry?.attributes.position) return;
    const vertices = geometry.attributes.position.count;
    const count = (geometry.index?.count ?? vertices) * (object.isInstancedMesh ? object.count : 1);
    if (!count) return;
    if (object.isMesh) {
      stats.meshes++;
      stats.triangles += Math.floor(count / 3);
      for (const material of [].concat(object.material)) materials.add(material);
    } else if (object.isPoints) {
      stats.points += count;
      object.material.size = Math.min(3.5, Math.max(1.25, 480 / Math.sqrt(count)));
      if (!geometry.attributes.color && !object.material.map && object.material.color.getHex() === 0xffffff)
        object.material.color.setHex(0x7197bd);
    }

    // Reuse accessor bounds for large buffers. Skins and instances have object-level bounds.
    const owner = object.isInstancedMesh || object.isSkinnedMesh ? object : geometry;
    if (!measured.has(owner) && (!owner.boundingBox || vertices < 50000)) owner.computeBoundingBox();
    measured.add(owner);
    const box = owner.boundingBox.clone().applyMatrix4(object.matrixWorld);
    const radius = box.getSize(new Vector3()).length() / 2;
    if (!box.isEmpty() && Number.isFinite(radius)) parts.push({ box, radius, center: box.getCenter(new Vector3()) });
  });
  if (!parts.length) throw new Error("Empty model");

  // Ignore extreme outliers (distant spares, sky domes) for the initial fit only.
  const bounds = new Box3();
  let visible = parts, overview = parts;
  if (parts.length >= 4) {
    const median = new Vector3();
    for (const axis of ["x", "y", "z"]) {
      parts.sort((a, b) => a.center[axis] - b.center[axis]);
      median[axis] = parts[Math.floor(parts.length / 2)].center[axis];
    }
    for (const part of parts) part.extent = median.distanceTo(part.center) + part.radius;
    parts.sort((a, b) => a.extent - b.extent);
    const extent = parts[Math.floor((parts.length - 1) * 0.75)].extent;
    if (extent > 0) {
      visible = parts.filter((part) => part.extent <= 8 * extent);
      overview = parts.length > 40 ? visible.filter((part) => part.extent <= 4 * extent) : visible;
    }
  }
  for (const part of overview) bounds.union(part.box);
  if (!bounds.getSize(new Vector3()).length()) bounds.expandByScalar(0.5);
  stats.camera = Boolean(source);
  const boxes = overview.length > 4 ? overview.map(p => p.box) : [bounds];
  const full = visible === overview ? boxes : visible.map(p => p.box);
  return { bounds, boxes, full, materials, stats, source };
}

// Use an independent world-space camera. OrbitControls can then move it without
// changing the authored transform or losing the roll inherited from a parent.
function originalView(source, bounds) {
  const camera = source.clone(false);
  source.getWorldPosition(camera.position);
  source.getWorldQuaternion(camera.quaternion);
  camera.scale.setScalar(1);
  camera.up.set(0, 1, 0).applyQuaternion(camera.quaternion);
  const forward = new Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
  const depth = bounds.getCenter(new Vector3()).sub(camera.position).dot(forward);
  const distance = depth > camera.near ? depth : bounds.getSize(new Vector3()).length() / 4;
  const target = camera.position.clone().addScaledVector(forward, distance);
  return { camera, target };
}

// Keep the initial framing tight for both full-height characters and wide environments.
function fit({ bounds, boxes, full }, camera, controls, view) {
  if (view !== "default") boxes = full;
  const target = bounds.getCenter(new Vector3());
  const direction = new Vector3(...views[view]).normalize();
  const span = bounds.getSize(new Vector3());
  if (view === "default" && span.y < Math.min(span.x, span.z) * 0.5) {
    const sideways = (span.z > span.x) === (camera.aspect > 1);
    direction.set(sideways ? 1 : 0.45, 0.84, sideways ? 0.45 : 1).normalize();
  }
  const right = new Vector3().crossVectors(camera.up, direction).normalize();
  const up = new Vector3().crossVectors(direction, right);
  const slope = Math.tan(camera.fov * Math.PI / 360) / 1.12;
  // Fit the individual boxes in perspective. A single rotated scene box leaves
  // a lot of empty screen when the near and far buildings have different heights.
  const corner = new Vector3();
  let left = -Infinity, rightmost = -Infinity, bottom = -Infinity, top = -Infinity;
  for (const { min, max } of boxes) for (let i = 0; i < 8; i++) {
    corner.set(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z).sub(target);
    const x = corner.dot(right) / (slope * camera.aspect), y = corner.dot(up) / slope, z = corner.dot(direction);
    left = Math.max(left, z - x);
    rightmost = Math.max(rightmost, z + x);
    bottom = Math.max(bottom, z - y);
    top = Math.max(top, z + y);
  }
  const distance = Math.max(left + rightmost, bottom + top) / 2;
  target.addScaledVector(right, (rightmost - left) * slope * camera.aspect / 2);
  target.addScaledVector(up, (top - bottom) * slope / 2);
  controls.target0.copy(target);
  controls.position0.copy(target).addScaledVector(direction, distance);
  controls.maxDistance = 10 * distance;
  camera.far = 12 * distance;
  camera.updateProjectionMatrix();
  return distance;
}

export function mount(container, url) {
  const status = document.createElement("span");
  status.setAttribute("role", "status");
  status.textContent = "Loading model…";
  container.append(status);
  const manager = new LoadingManager();
  let closed = false, blocked = false, firstRequest = true;
  manager.setURLModifier((raw) => {
    const asset = new URL(raw, location.href);
    const conversion = firstRequest && /^\/api\/model-file\/[a-f0-9]{64}$/.test(asset.pathname);
    firstRequest = false;
    if (asset.protocol === "data:" || asset.protocol === "blob:" ||
        (asset.origin === location.origin && (asset.pathname.startsWith("/files/") || conversion))) return asset.href;
    blocked = true;
    throw new Error("External model resource");
  });

  let renderer, controls, observer, environment, scenes, materials, resize, render;
  let direction = "default", wireframe = false, rotating = false, frame = 0, last = 0;
  function tick(time) {
    if (closed || !rotating) return;
    controls.update(Math.max(0, Math.min((time - last) / 1000, 0.1)));
    last = time;
    frame = requestAnimationFrame(tick);
  }

  function dispose() {
    cancelAnimationFrame(frame);
    manager.abort();
    observer?.disconnect();
    controls?.dispose();
    if (scenes) release(scenes);
    environment?.dispose();
    if (renderer) {
      renderer.domElement.remove();
      renderer.dispose();
      renderer.forceContextLoss();
    }
  }

  function cleanup() {
    status.remove();
    if (closed) return;
    closed = true;
    dispose();
  }
  cleanup.view = (name) => {
    if (closed || (name !== "camera" && !Object.hasOwn(views, name))) return;
    direction = name;
    resize?.(true);
  };
  cleanup.reset = () => cleanup.view("default");
  cleanup.orbit = (enabled) => {
    rotating = Boolean(enabled);
    if (closed || !controls) return;
    controls.autoRotate = rotating;
    cancelAnimationFrame(frame);
    if (rotating) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    }
  };
  cleanup.wireframe = (enabled) => {
    wireframe = Boolean(enabled);
    if (closed || !materials) return;
    for (const material of materials) material.wireframe = wireframe;
    render();
  };

  function fail(error) {
    if (closed) return;
    closed = true;
    dispose();
    const message = blocked ? "Preview blocked. Store the model’s resources locally."
      : /WebGL/i.test(error?.message) ? "Enable WebGL to preview this model."
      : "Couldn’t preview this model. Check the file and its textures.";
    status.textContent = message;
    container.dispatchEvent(new CustomEvent("model-error", { detail: { message } }));
  }

  new GLTFLoader(manager).loadAsync(url).then((gltf) => {
    if (closed) return release(gltf.scenes);
    scenes = gltf.scenes;
    const model = inspect(gltf);
    const { bounds, stats, source } = model;
    materials = model.materials;
    for (const material of materials) material.wireframe = wireframe;
    const size = bounds.getSize(new Vector3()).length();
    if (blocked || !size || !Number.isFinite(size)) throw new Error("Invalid model");

    const heavy = stats.triangles + stats.points > 1000000;
    renderer = new WebGLRenderer({ antialias: !heavy, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, heavy ? 1 : 2));
    renderer.toneMapping = NeutralToneMapping;
    // Keep detail in signs and lit windows when the scene has many emissive textures.
    if ([...materials].filter((m) => m.emissiveMap).length > 8) renderer.toneMappingExposure = 0.54;
    const canvas = renderer.domElement;
    canvas.style.cssText = "display:block;width:100%;height:100%;min-width:0;min-height:0";
    canvas.tabIndex = 0;
    canvas.setAttribute("aria-label", "3D model. Drag or use arrows to rotate. Scroll or use + and − to zoom. Double-click or press Home to reset.");
    const scene = new Scene();
    const room = new RoomEnvironment();
    const generator = new PMREMGenerator(renderer);
    try {
      environment = generator.fromScene(room, 0, 0.1, 100, { size: 128 });
      scene.environment = environment.texture;
      scene.environmentIntensity = 0.68;
    } finally {
      room.dispose();
      generator.dispose();
    }
    const key = new DirectionalLight(0xfff8ef, 1.55);
    key.position.set(4, 6, 3);
    scene.add(gltf.scene, key);

    let camera;
    render = () => renderer.render(scene, camera);
    let distance = 0, lastWidth = 0, lastHeight = 0;
    resize = (reset = false) => {
      const { clientWidth: width, clientHeight: height } = container;
      if (!width || !height || closed) return;
      if (!reset && lastWidth === width && lastHeight === height) return;
      lastWidth = width;
      lastHeight = height;
      if (direction === "camera" && !source) direction = "default";
      const authored = direction === "camera";
      if (reset || !controls) {
        controls?.dispose();
        const preset = authored ? originalView(source, bounds) : null;
        camera = preset?.camera || new PerspectiveCamera(38, 1, size / 5000);
        controls = new OrbitControls(camera, canvas);
        controls.cursorStyle = "grab";
        controls.minDistance = Math.max(size / 10000, camera.near);
        if (preset) {
          controls.target.copy(preset.target);
          controls.maxDistance = Math.max(controls.getDistance(), camera.far * 0.8);
          controls.update();
        }
      }
      renderer.setSize(width, height, false);
      controls.removeEventListener("change", render);
      if (authored) {
        // Letterbox the saved composition, including portrait cameras on wide screens.
        const ratio = camera.isPerspectiveCamera ? camera.aspect :
          (camera.right - camera.left) / (camera.top - camera.bottom);
        const w = Math.min(width, height * ratio), h = Math.min(height, width / ratio);
        renderer.setViewport((width - w) / 2, (height - h) / 2, w, h);
      } else {
        camera.aspect = width / height;
        const next = fit(model, camera, controls, direction);
        if (distance && !reset) {
          camera.position.sub(controls.target).multiplyScalar(next / distance).add(controls.target);
          controls.update();
        } else controls.reset();
        distance = next;
      }
      controls.autoRotate = rotating;
      controls.addEventListener("change", render);
      render();
    };
    resize();
    canvas.addEventListener("dblclick", cleanup.reset);
    canvas.addEventListener("keydown", (event) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const action = {
        ArrowLeft: () => controls.rotateLeft(0.15), ArrowRight: () => controls.rotateLeft(-0.15),
        ArrowUp: () => controls.rotateUp(0.15), ArrowDown: () => controls.rotateUp(-0.15),
        "+": () => controls.dollyIn(0.85), "-": () => controls.dollyOut(0.85),
        Home: cleanup.reset,
      }[event.key];
      if (action) {
        event.preventDefault();
        event.stopPropagation();
        action();
      }
    });
    observer = new ResizeObserver(() => resize());
    observer.observe(container);
    status.replaceWith(canvas);
    cleanup.orbit(rotating);
    container.dispatchEvent(new CustomEvent("model-ready", { detail: stats }));
  }).catch(fail);
  return cleanup;
}
