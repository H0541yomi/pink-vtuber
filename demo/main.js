/**
 * Test bench for the exported avatar. It loads a VRM with three-vrm, gives every expression a slider, and drives the
 * face and head from the webcam with MediaPipe's 52 ARKit-named blendshapes ("Perfect Sync").
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { FaceLandmarker, FilesetResolver } from '@mediapipe/tasks-vision';

// The wasm runtime must match the installed @mediapipe/tasks-vision version (pinned in package.json).
const MEDIAPIPE_WASM = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.3.0/wasm';
const FACE_MODEL =
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';
const MODELS = { 'VRM 1.0': '/pink_vtuber.vrm', 'VRM 0.x (VSeeFace copy)': '/pink_vtuber_vrm0.vrm' };
const VIEWS = {
  face: { position: [0, 1.44, 0.8], target: [0, 1.42, 0] },
  body: { position: [0, 0.88, 3.6], target: [0, 0.8, 0] },
};
// Lowers the arms from the T-pose rest to the reference sheets' A-pose (about 66 degrees down).
const RELAXED_ARMS = [['leftUpperArm', -1.15], ['rightUpperArm', 1.15]];

const viewport = document.querySelector('#viewport');
const statusLine = document.querySelector('#status');
const modelSelect = document.querySelector('#model');
const webcamButton = document.querySelector('#webcam');
const mirrorBox = document.querySelector('#mirror');
const flipSidesBox = document.querySelector('#flip-sides');
const followBox = document.querySelector('#follow');
const turnSlider = document.querySelector('#turn');
const filterInput = document.querySelector('#filter');
const expressionList = document.querySelector('#expressions');
const cameraVideo = document.querySelector('#camera');

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
viewport.append(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xe9e6ee);
const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 50);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
const keyLight = new THREE.DirectionalLight(0xffffff, Math.PI);
keyLight.position.set(0.6, 1.2, 2);
scene.add(keyLight);

const loader = new GLTFLoader();
loader.register(createVrmPlugin);

let avatar = null;
let faceLandmarker = null;
let webcamStream = null;
let lastVideoTime = -1;
let previousTime = performance.now();
const manualValues = new Map(); // expression name -> slider value
const trackedValues = new Map(); // expression name -> latest webcam value (wins while tracking)
const sliders = new Map(); // expression name -> { input, output }
const headTarget = new THREE.Quaternion(); // tracked head rotation, in VRM 1.0 axes
const smoothedHead = new THREE.Quaternion();
const identity = new THREE.Quaternion();
const partialRotation = new THREE.Quaternion();
const boneRotation = new THREE.Quaternion();
const faceMatrix = new THREE.Matrix4();
const facePosition = new THREE.Vector3();
const faceScale = new THREE.Vector3();
const upAxis = new THREE.Vector3(0, 1, 0);
const frontAxis = new THREE.Vector3(0, 0, 1);

/** Lets GLTFLoader read the VRM extensions: humanoid, expressions, look-at, spring bones and MToon materials. */
function createVrmPlugin(parser) {
  return new VRMLoaderPlugin(parser);
}

/** Shows progress and errors at the top of the control panel. */
function setStatus(message) {
  statusLine.textContent = message;
}

/** Keeps the canvas and the camera's aspect ratio in step with the viewport size. */
function resize() {
  renderer.setSize(viewport.clientWidth, viewport.clientHeight);
  camera.aspect = viewport.clientWidth / viewport.clientHeight;
  camera.updateProjectionMatrix();
}

/** Moves the camera to a preset framing: "face" or "body". */
function frame(viewName) {
  const { position, target } = VIEWS[viewName];
  camera.position.set(...position);
  controls.target.set(...target);
  controls.update();
}

/** Sets a humanoid bone's rotation given in VRM 1.0 axes. VRM 0.x rigs face the other way, so x and z flip. */
function setBoneRotation(boneName, quaternion) {
  const node = avatar.humanoid.getNormalizedBoneNode(boneName);
  if (!node) return;
  node.quaternion.copy(quaternion);
  if (avatar.meta.metaVersion === '0') {
    node.quaternion.x *= -1;
    node.quaternion.z *= -1;
  }
}

/** Loads a VRM by URL, replaces the current avatar with it, and rebuilds the expression sliders. */
async function loadAvatar(url) {
  setStatus('Loading model…');
  try {
    const gltf = await loader.loadAsync(url, reportProgress);
    const vrm = gltf.userData.vrm;
    VRMUtils.removeUnnecessaryVertices(gltf.scene);
    VRMUtils.combineSkeletons(gltf.scene);
    VRMUtils.rotateVRM0(vrm);
    if (avatar) {
      scene.remove(avatar.scene);
      VRMUtils.deepDispose(avatar.scene);
    }
    avatar = vrm;
    scene.add(vrm.scene);
    for (const [boneName, angle] of RELAXED_ARMS) {
      setBoneRotation(boneName, boneRotation.setFromAxisAngle(frontAxis, angle));
    }
    buildExpressionList();
    setStatus(`Loaded ${url.slice(1)}: ${vrm.expressionManager.expressions.length} expressions, ` +
              `${vrm.springBoneManager?.joints.size ?? 0} spring-bone joints.`);
  } catch (error) {
    setStatus(`Could not load ${url}: ${error.message}`);
  }
}

/** Shows the download progress while a model loads. */
function reportProgress(event) {
  if (event.total) setStatus(`Loading model… ${Math.round((100 * event.loaded) / event.total)}%`);
}

/** Rebuilds the slider list in three groups: VRM presets, extras and manga marks, then the 52 ARKit shapes. */
function buildExpressionList() {
  expressionList.replaceChildren();
  sliders.clear();
  manualValues.clear();
  trackedValues.clear();
  const presetNames = new Set(Object.keys(avatar.expressionManager.presetExpressionMap));
  const groups = { 'VRM presets': [], 'Extras and manga marks': [], 'ARKit (Perfect Sync)': [] };
  for (const { expressionName } of avatar.expressionManager.expressions) {
    if (presetNames.has(expressionName)) groups['VRM presets'].push(expressionName);
    else if (/^[a-z]/.test(expressionName)) groups['ARKit (Perfect Sync)'].push(expressionName);
    else groups['Extras and manga marks'].push(expressionName);
  }
  for (const [title, names] of Object.entries(groups)) {
    if (names.length === 0) continue;
    const heading = document.createElement('h3');
    heading.textContent = `${title} (${names.length})`;
    expressionList.append(heading);
    for (const name of names) expressionList.append(createSliderRow(name));
  }
  applyFilter();
}

/** Creates one labelled 0–1 slider that sets an expression's manual value. */
function createSliderRow(name) {
  const row = document.createElement('label');
  row.className = 'expression';
  row.dataset.name = name.toLowerCase();
  const label = document.createElement('span');
  label.textContent = name;
  label.title = name;
  const input = Object.assign(document.createElement('input'), { type: 'range', min: 0, max: 1, step: 0.01, value: 0 });
  input.dataset.expression = name;
  input.addEventListener('input', handleSliderInput);
  const output = document.createElement('output');
  output.textContent = '0.00';
  row.append(label, input, output);
  sliders.set(name, { input, output });
  return row;
}

/** Stores a moved slider's value as that expression's manual value. */
function handleSliderInput(event) {
  manualValues.set(event.target.dataset.expression, Number(event.target.value));
}

/** Hides the expression rows whose names do not contain the filter text. */
function applyFilter() {
  const text = filterInput.value.trim().toLowerCase();
  for (const row of expressionList.querySelectorAll('.expression')) row.hidden = !row.dataset.name.includes(text);
}

/** Sets every manual expression value back to zero. */
function clearExpressions() {
  manualValues.clear();
  for (const { input } of sliders.values()) input.value = 0;
}

/** Pushes the current expression values to the avatar. Webcam values win over manual ones while tracking runs. */
function applyExpressions() {
  for (const [name, { input, output }] of sliders) {
    const tracked = trackedValues.get(name);
    const value = tracked ?? manualValues.get(name) ?? 0;
    avatar.expressionManager.setValue(name, value);
    if (tracked !== undefined) input.value = tracked;
    const text = value.toFixed(2);
    if (output.textContent !== text) output.textContent = text;
  }
}

/** Creates the MediaPipe face tracker, falling back to the CPU if the GPU path fails. */
async function createFaceLandmarker() {
  const fileset = await FilesetResolver.forVisionTasks(MEDIAPIPE_WASM);
  const options = {
    runningMode: 'VIDEO',
    numFaces: 1,
    outputFaceBlendshapes: true,
    outputFacialTransformationMatrixes: true,
  };
  try {
    return await FaceLandmarker.createFromOptions(fileset, { ...options, baseOptions: { modelAssetPath: FACE_MODEL, delegate: 'GPU' } });
  } catch {
    return FaceLandmarker.createFromOptions(fileset, { ...options, baseOptions: { modelAssetPath: FACE_MODEL, delegate: 'CPU' } });
  }
}

/** Starts webcam face tracking, or stops it if it is running. */
async function toggleWebcam() {
  if (webcamStream) {
    stopWebcam();
    return;
  }
  webcamButton.disabled = true;
  try {
    setStatus('Loading the face tracker…');
    faceLandmarker ??= await createFaceLandmarker();
    setStatus('Waiting for camera permission…');
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
    cameraVideo.srcObject = webcamStream;
    await cameraVideo.play();
    webcamButton.textContent = 'Stop webcam tracking';
    setStatus('Tracking: blink, talk, smile, puff your cheeks, turn your head.');
  } catch (error) {
    stopWebcam();
    setCleanView(false); // show the panel, so the error is visible even inside OBS
    setStatus(`Webcam tracking failed: ${error.message}`);
  } finally {
    webcamButton.disabled = false;
  }
}

/** Stops the camera and hands the face and head back to the sliders. */
function stopWebcam() {
  for (const track of webcamStream?.getTracks() ?? []) track.stop();
  webcamStream = null;
  cameraVideo.srcObject = null;
  trackedValues.clear();
  headTarget.identity();
  webcamButton.textContent = 'Start webcam tracking';
  setStatus('Webcam stopped.');
}

/** Swaps a name's trailing side, so a mirrored face drives the avatar's opposite side. */
function oppositeSide(side) {
  return side === 'Left' ? 'Right' : 'Left';
}

/** Stretches blink scores, because MediaPipe rarely reports a fully shut eye. Other shapes pass through unchanged. */
function remapScore(name, score) {
  // ponytail: one fixed curve for blinks; add per-shape calibration sliders if other shapes feel weak.
  return name.startsWith('eyeBlink') ? THREE.MathUtils.clamp((score - 0.15) / 0.45, 0, 1) : score;
}

/** Reads the newest webcam frame. Blendshapes become expression values; the face pose becomes the head target. */
function trackFace() {
  if (!webcamStream || cameraVideo.readyState < 2 || cameraVideo.currentTime === lastVideoTime) return;
  lastVideoTime = cameraVideo.currentTime;
  const result = faceLandmarker.detectForVideo(cameraVideo, performance.now());
  const categories = result.faceBlendshapes[0]?.categories;
  const matrix = result.facialTransformationMatrixes[0];
  if (!categories || !matrix) return; // no face in view: hold the last pose
  const swapSides = mirrorBox.checked !== flipSidesBox.checked;
  for (const { categoryName, score } of categories) {
    const name = swapSides ? categoryName.replace(/(Left|Right)$/, oppositeSide) : categoryName;
    if (sliders.has(name)) trackedValues.set(name, remapScore(name, score));
  }
  // MediaPipe's face frame matches VRM 1.0's: +X is the person's left, +Y up, +Z out of the face. The translation
  // (the face's distance, tens of cm) shows the memory layout: it sits in data[14] column-major, data[11] row-major.
  faceMatrix.fromArray(matrix.data);
  if (Math.abs(matrix.data[11]) > Math.abs(matrix.data[14])) faceMatrix.transpose();
  faceMatrix.decompose(facePosition, headTarget, faceScale);
  if (mirrorBox.checked) {
    headTarget.y *= -1; // a mirror image turns and tilts the other way
    headTarget.z *= -1;
  }
}

/** Eases the neck and head toward the tracked pose (40% neck, 60% head) and turns the body by the slider. */
function poseBody(delta) {
  smoothedHead.slerp(headTarget, 1 - Math.exp(-delta * 18));
  setBoneRotation('neck', partialRotation.slerpQuaternions(identity, smoothedHead, 0.4));
  setBoneRotation('head', partialRotation.slerpQuaternions(identity, smoothedHead, 0.6));
  setBoneRotation('hips', boneRotation.setFromAxisAngle(upAxis, THREE.MathUtils.degToRad(Number(turnSlider.value))));
}

/** Points the eyes at the camera, unless webcam tracking drives them through the ARKit eye-look shapes. */
function aimEyes() {
  const follow = followBox.checked && !webcamStream;
  avatar.lookAt.target = follow ? camera : null;
  if (!follow) avatar.lookAt.reset();
}

/** Runs every frame: webcam tracking, expressions, head pose, eyes and springs, then draws. */
function animate(time) {
  const delta = Math.min((time - previousTime) / 1000, 0.1);
  previousTime = time;
  if (avatar) {
    trackFace();
    applyExpressions();
    poseBody(delta);
    aimEyes();
    avatar.update(delta);
  }
  controls.update();
  renderer.render(scene, camera);
}

/** Loads whichever export the model menu names. */
function handleModelChange() {
  loadAvatar(modelSelect.value);
}

/** Reframes the camera from a view button. */
function handleViewClick(event) {
  frame(event.currentTarget.dataset.view);
}

/** Shows or hides the control panel, so a screen capture (OBS virtual camera) shows only the avatar. */
function setCleanView(clean) {
  document.body.classList.toggle('clean', clean);
  resize();
}

/** H toggles the controls and Esc brings them back. H is matched by the typed character, so any layout works. */
function handleKeyDown(event) {
  if (event.metaKey || event.ctrlKey || event.altKey || event.target.type === 'search') return; // shortcuts, filter typing
  if (event.key.toLowerCase() === 'h') setCleanView(!document.body.classList.contains('clean'));
  else if (event.key === 'Escape') setCleanView(false);
}

/** Hides the controls from the panel button, for mouse users. */
function handleHideClick() {
  setCleanView(true);
}

for (const [label, url] of Object.entries(MODELS)) modelSelect.add(new Option(label, url));
modelSelect.addEventListener('change', handleModelChange);
for (const button of document.querySelectorAll('[data-view]')) button.addEventListener('click', handleViewClick);
webcamButton.addEventListener('click', toggleWebcam);
filterInput.addEventListener('input', applyFilter);
document.querySelector('#clear').addEventListener('click', clearExpressions);
window.addEventListener('resize', resize);
window.addEventListener('keydown', handleKeyDown);
document.querySelector('#hide-controls').addEventListener('click', handleHideClick);
resize();
frame('face');
loadAvatar(modelSelect.value);
renderer.setAnimationLoop(animate);
// ?obs: for an OBS Browser Source, where nothing can be clicked. Controls hidden, tracking starts by itself.
if (new URLSearchParams(window.location.search).has('obs')) {
  setCleanView(true);
  toggleWebcam();
}
