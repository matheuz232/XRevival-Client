// 3D view of a weapon: loads it assembled, paints the skins on the fly and draws the small pictures
import * as THREE from 'three';
import { GLTFLoader } from './lib/loaders/GLTFLoader.js';
import { RoomEnvironment } from './lib/environments/RoomEnvironment.js';
import { OrbitControls } from './lib/controls/OrbitControls.js';
import { ask, upload } from './common.js';

const models = new GLTFLoader();
const pictures = new THREE.TextureLoader();

// --- memory of the graphics card: textures are reduced to LONGEST and whatever leaves the memory is released
const LONGEST = 1024;
const KEPT = 12;
const memory = new Map();

function texturesOf(object) {
  const found = new Set();
  object.traverse?.((mesh) => {
    if (!mesh.isMesh) return;
    for (const material of [mesh.material, mesh.userData.original].flat()) for (const x of Object.values(material || {})) if (x?.isTexture) found.add(x);
  });
  return found;
}

function release(promise) {
  promise.then(
    (x) => {
      if (x.isTexture) return x.dispose();
      texturesOf(x.scene).forEach((texture) => texture.dispose());
      x.scene.traverse((mesh) => mesh.isMesh && mesh.geometry.dispose());
    },
    () => 0,
  );
}

function remember(key, load) {
  let promise = memory.get(key);
  memory.delete(key);
  if (!promise) {
    promise = load();
    promise.catch(() => memory.delete(key));
  }
  memory.set(key, promise); // the last one used goes to the end
  if (memory.size > KEPT) {
    const [oldest, old] = memory.entries().next().value;
    memory.delete(oldest);
    release(old);
  }
  return promise;
}

async function shrink(texture) {
  const image = texture.image;
  const longest = image && Math.max(image.width, image.height);
  if (!longest || longest <= LONGEST) return;
  const size = (n) => Math.max(1, Math.round((n * LONGEST) / longest));
  texture.image = await createImageBitmap(image, {
    resizeWidth: size(image.width),
    resizeHeight: size(image.height),
    resizeQuality: 'high',
    premultiplyAlpha: 'none',
    colorSpaceConversion: 'none',
  });
  image.close?.();
  texture.source.needsUpdate = true;
  texture.needsUpdate = true;
}

const loadTexture = (address, color) =>
  remember(`texture ${address} ${color}`, async () => {
    const texture = await pictures.loadAsync(address);
    await shrink(texture);
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.flipY = false;
    texture.anisotropy = 8;
    if (color) texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  });

const loadModel = (address) =>
  remember('model ' + address, async () => {
    const model = await models.loadAsync(address);
    const done = new Map();
    for (const texture of texturesOf(model.scene)) {
      if (!done.has(texture.source)) done.set(texture.source, shrink(texture));
      await done.get(texture.source);
    }
    return model;
  });

async function assembled(weapon, attachments, skin) {
  const answer = await ask('weapon', { weapon, attachments, skin });
  if (answer.error) throw Error(answer.error);
  return answer;
}

// --- skins: the picture is projected along the three axes, only where the mask of the weapon allows it
const PATTERN = 't = (c0 * t.r + c1 * t.g + c2 * t.b) / max(t.r + t.g + t.b, .01);';
const PICTURE = 't *= tint * 1.6;';
const DECLARE = 'varying vec3 vPlace; varying vec3 vFacing;';
const blend = (channels) => `#include <map_fragment>
  vec3 w = pow(abs(normalize(vFacing)), vec3(6.));
  w /= w.x + w.y + w.z;
  vec3 p = vPlace * size;
  vec3 t = texture2D(drawing, p.zy).rgb * w.x + texture2D(drawing, p.zx).rgb * w.y + texture2D(drawing, p.xy).rgb * w.z;
  ${channels ? PATTERN : PICTURE}
  painted = texture2D(mask, vMapUv).r;
  float light = dot(diffuseColor.rgb, vec3(.3, .6, .1));
  diffuseColor.rgb = mix(diffuseColor.rgb, t * (.82 + .9 * min(light, .4)), painted);`;

async function applyPaint(object, { paint, gltf }) {
  const channels = !!paint?.pattern;
  const drawing = paint && (await loadTexture('/img?n=' + encodeURIComponent(paint.pattern || paint.picture), !channels));
  const folder = gltf.slice(0, gltf.lastIndexOf('/') + 1);
  const meshes = [];
  object.traverse((mesh) => mesh.isMesh && meshes.push(mesh));
  await Promise.all(
    meshes.map(async (mesh) => {
      const original = (mesh.userData.original ||= mesh.material);
      mesh.material = original;
      if (!paint || !original.userData.mask) return;
      const mask = await loadTexture(folder + original.userData.mask);
      const colors = [0, 1, 2].map((i) => new THREE.Color(paint.colors?.[i] ?? 0));
      const material = original.clone();
      material.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, {
          drawing: { value: drawing },
          mask: { value: mask },
          tint: { value: new THREE.Vector3(...(paint.tint || [1, 1, 1])) },
          c0: { value: colors[0] },
          c1: { value: colors[1] },
          c2: { value: colors[2] },
          size: { value: (paint.scale?.[0] || 1) * 0.45 },
        });
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', '#include <common>\n' + DECLARE)
          .replace('#include <begin_vertex>', '#include <begin_vertex>\nvPlace = position; vFacing = normal;');
        shader.fragmentShader = shader.fragmentShader
          .replace(
            '#include <common>',
            `#include <common>\n${DECLARE} uniform sampler2D drawing, mask; uniform vec3 tint, c0, c1, c2; uniform float size; float painted;`,
          )
          .replace('#include <map_fragment>', blend(channels))
          .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nmetalnessFactor = mix(metalnessFactor, .35, painted);')
          .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, .42, painted);');
      };
      material.customProgramCacheKey = () => 'paint' + channels;
      mesh.material = material;
    }),
  );
}

// --- scene
function boxOf(object) {
  const box = new THREE.Box3().setFromObject(object);
  return { center: box.getCenter(new THREE.Vector3()), size: box.getSize(new THREE.Vector3()) };
}
function lamp(color, strength, ...place) {
  const light = new THREE.DirectionalLight(color, strength);
  light.position.set(...place);
  return light;
}
function sceneFor(renderer) {
  const scene = new THREE.Scene();
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.03).texture;
  scene.environmentIntensity = 1.15;
  scene.add(lamp(0xffffff, 2.6, -3, 4, -1.5), lamp(0xffffff, 3.2, 2, 2.5, 1.5), lamp(0xdfe8ff, 0.9, -3, -0.6, 1));
  return scene;
}
function newRenderer(options) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, ...options });
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.25;
  renderer.setClearColor(0, 0);
  return renderer;
}
function discard(renderer) {
  renderer.dispose();
  renderer.forceContextLoss();
  renderer.domElement.remove();
}

export class Viewer {
  /** place = where it is drawn; dots = its children with data-socket follow the sockets of the weapon */
  constructor(place, dots) {
    this.place = place;
    this.dots = dots;
    this.renderer = newRenderer();
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    place.append(this.renderer.domElement);
    this.scene = sceneFor(this.renderer);
    this.glow = new THREE.PointLight(0xffffff, 0);
    this.glow.position.set(1.2, 0.5, -1);
    this.scene.add(this.glow);
    this.camera = new THREE.PerspectiveCamera(22, 1, 0.02, 30);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.07, enablePan: false, rotateSpeed: 0.8, minPolarAngle: 0.35, maxPolarAngle: 2.6 });
    this.touched = 0;
    this.controls.addEventListener('start', () => (this.touched = Infinity));
    this.controls.addEventListener('end', () => (this.touched = performance.now()));
    this.request = 0;
    this.entrance = 1;
    this.flash = 0;
    this.watcher = new ResizeObserver(() => this.resize());
    this.watcher.observe(place);
    this.resize();
    const frame = (time) => {
      if (this.finished) return;
      requestAnimationFrame(frame);
      if (place.offsetParent && !document.hidden) this.draw(time);
    };
    requestAnimationFrame(frame);
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.place;
    if (!width || !height) return;
    this.renderer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (this.weapon) this.frameWeapon();
  }

  /** gives back the memory of the graphics card */
  remove() {
    this.finished = true;
    this.request++;
    this.watcher.disconnect();
    this.controls.dispose();
    discard(this.renderer);
  }

  color(color) {
    this.glow.color.set(color);
  }

  frameWeapon(fromTheStart) {
    const half = Math.tan((this.camera.fov * Math.PI) / 360);
    const { size } = this.box;
    const distance = Math.max((size.z / (2 * half * this.camera.aspect)) * 1.5, (size.y / (2 * half)) * 2.1);
    this.controls.minDistance = distance * 0.35;
    this.controls.maxDistance = distance * 1.5;
    const from = fromTheStart ? new THREE.Vector3(-1, 0.16, 0.42) : this.camera.position.clone().sub(this.controls.target);
    this.camera.position.copy(from.normalize().multiplyScalar(distance));
    this.controls.target.set(0, 0, 0);
    this.controls.update();
  }

  async show(uid, attachments, skin) {
    const key = JSON.stringify([uid, attachments, skin]);
    if (key === this.key) return;
    const request = ++this.request;
    this.key = key;
    this.place.classList.add('busy');
    try {
      const answer = await assembled(uid, attachments, skin);
      const object = (await loadModel(answer.gltf)).scene.clone(true);
      await applyPaint(object, answer);
      if (request !== this.request) return;
      const another = uid !== this.uid;
      this.uid = uid;
      this.weapon?.removeFromParent();
      this.weapon = new THREE.Group();
      this.weapon.add(object);
      this.scene.add(this.weapon);
      this.box = boxOf(object);
      object.position.copy(this.box.center).negate();
      this.sockets = answer.sockets;
      if (another) {
        this.entrance = 0;
        this.frameWeapon(true);
      } else this.flash = 1;
    } catch {
      if (request === this.request) this.key = null; // already shown as a notice; the next change tries again
    } finally {
      if (request === this.request) this.place.classList.remove('busy');
    }
  }

  draw(time) {
    if (this.weapon) {
      const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (this.entrance < 1) {
        this.entrance = Math.min(1, this.entrance + 0.035);
        const left = still ? 0 : (1 - this.entrance) ** 4;
        this.weapon.rotation.y = -0.9 * left;
        this.weapon.position.z = 0.5 * left;
      }
      if (!still && time - this.touched > 3500) this.weapon.rotation.y += (Math.sin(time / 4200) * 0.16 - this.weapon.rotation.y) * 0.02;
      this.flash = Math.max(0, this.flash - 0.03);
      this.glow.intensity = 5 + 14 * this.flash;
    }
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    if (this.weapon) this.placeDots();
  }

  placeDots() {
    const { clientWidth: width, clientHeight: height } = this.place;
    for (const dot of this.dots.children) {
      const at = this.sockets[dot.dataset.socket];
      dot.hidden = !at;
      if (!at) continue;
      const v = new THREE.Vector3(-at[0], at[1], at[2]).sub(this.box.center).applyMatrix4(this.weapon.matrixWorld).project(this.camera);
      dot.style.transform = `translate(${((v.x + 1) * width) / 2}px,${((1 - v.y) * height) / 2}px)`;
    }
  }
}

// --- small pictures: drawn once and kept in assets/
const WIDTH = 520;
const HEIGHT = 210;
const FIELD = 12;
const finished = new Map();
let studio;
let idle;
let queue = Promise.resolve();
const enqueue = (work) => (queue = queue.catch(() => 0).then(work));

function closeStudio() {
  if (studio) discard(studio.renderer);
  studio = null;
}

async function drawSmall(answer) {
  if (!studio) {
    const renderer = newRenderer({ preserveDrawingBuffer: true });
    renderer.setSize(WIDTH, HEIGHT);
    studio = { renderer, scene: sceneFor(renderer), camera: new THREE.PerspectiveCamera(FIELD, WIDTH / HEIGHT, 0.05, 60) };
  }
  const { renderer, scene, camera } = studio;
  const key = 'model ' + answer.gltf;
  const onlyForThis = !memory.has(key);
  const object = (await loadModel(answer.gltf)).scene.clone(true);
  await applyPaint(object, answer);
  scene.add(object);
  const { center, size } = boxOf(object);
  const half = Math.tan((FIELD * Math.PI) / 360);
  const distance = Math.max(size.z / ((2 * half * WIDTH) / HEIGHT), size.y / (2 * half)) * 1.08;
  camera.position.set(center.x - distance, center.y + distance * 0.04, center.z);
  camera.lookAt(center);
  renderer.render(scene, camera);
  object.removeFromParent();
  const blob = await new Promise((done) => renderer.domElement.toBlob(done, 'image/webp', 0.92));
  await upload('thumbnail?key=' + answer.key, blob);
  if (onlyForThis && memory.has(key)) {
    release(memory.get(key));
    memory.delete(key);
  }
  clearTimeout(idle);
  idle = setTimeout(() => enqueue(closeStudio), 4000);
  return URL.createObjectURL(blob);
}

export function thumbnail(image, uid, attachments = [], skin = null) {
  const key = JSON.stringify([uid, attachments, skin]);
  image.dataset.key = key;
  if (!finished.has(key)) {
    const work = (async () => {
      const answer = await assembled(uid, attachments, skin);
      const saved = `/thumbnail/${answer.key}.webp`;
      return (await fetch(saved)).ok ? saved : enqueue(() => drawSmall(answer));
    })();
    work.catch(() => finished.delete(key));
    finished.set(key, work);
  }
  return finished.get(key).then(
    (address) => image.dataset.key === key && (image.src = address),
    () => 0,
  );
}

export const freeMemory = () =>
  enqueue(() => {
    closeStudio();
    memory.forEach(release);
    memory.clear();
  });
