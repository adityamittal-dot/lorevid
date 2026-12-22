# lorevid hero clips on Kaggle's free GPU (T4). Pushed and run by herokaggle.py; JOBS is filled in at push time.
#
# Wan 2.2 image-to-video 14B (open weights, Apache-2.0), GGUF Q4 (QuantStack) + lightx2v 4-step distill LoRAs,
# run headless in ComfyUI. Each job animates one wiki still into ~5 s of subtle motion, 16 fps -> 32 fps.
# Output: /kaggle/working/<key>.mp4 + manifest.json (per-job status, timings, errors).
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request

JOBS = []  # __JOBS__

T0 = time.time()
WORK = "/kaggle/working"
BASE = "/tmp/hero"
COMFY = f"{BASE}/ComfyUI"
MODELS = {
    "diffusion_models": [
        ("QuantStack/Wan2.2-I2V-A14B-GGUF", "HighNoise/Wan2.2-I2V-A14B-HighNoise-Q4_K_M.gguf"),
        ("QuantStack/Wan2.2-I2V-A14B-GGUF", "LowNoise/Wan2.2-I2V-A14B-LowNoise-Q4_K_M.gguf"),
    ],
    "loras": [
        ("Comfy-Org/Wan-2.2", "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"),
        ("Comfy-Org/Wan-2.2", "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"),
    ],
    "text_encoders": [("Comfy-Org/Wan-2.2", "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors")],
    "vae": [("Comfy-Org/Wan-2.2", "split_files/vae/wan_2.1_vae.safetensors")],
}
PROMPT = ("anime scene, the same frame comes alive with subtle natural motion: hair and clothes sway in the wind, "
          "slight breathing, drifting dust and light particles, gentle slow camera push-in, original art style, "
          "clean line art, same colours, same characters, same composition")
NEG = ("new characters, extra limbs, morphing, distorted face, text, watermark, subtitles, scene change, cut, "
       "flicker, blurry, low quality, jpeg artifacts, static, frozen")
manifest = {"jobs": {}, "env": {}}


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def sh(cmd, **kw):
    log("$", cmd if isinstance(cmd, str) else " ".join(cmd))
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=True, **kw)


def save_manifest():
    with open(f"{WORK}/manifest.json", "w") as f:
        json.dump(manifest, f, indent=1)


def setup():
    os.makedirs(BASE, exist_ok=True)
    for c in ("nvidia-smi --query-gpu=name,memory.total --format=csv", "free -g", f"df -h /tmp {WORK}"):
        try:
            manifest["env"][c] = subprocess.run(c, shell=True, capture_output=True, text=True).stdout
            log(manifest["env"][c])
        except Exception:
            pass
    sh(f"git clone -q --depth 1 https://github.com/comfyanonymous/ComfyUI {COMFY}")
    sh(f"git clone -q --depth 1 https://github.com/city96/ComfyUI-GGUF {COMFY}/custom_nodes/ComfyUI-GGUF")
    # keep Kaggle's CUDA torch: install everything else ComfyUI needs
    import re
    keep_kaggle = {"torch", "torchvision", "torchaudio"}           # Kaggle's CUDA builds; never replace them
    reqs = [l.strip() for l in open(f"{COMFY}/requirements.txt") if l.strip() and not l.startswith("#")
            and re.split(r"[<>=!~;\[ ]", l.strip())[0].lower() not in keep_kaggle]
    sh([sys.executable, "-m", "pip", "install", "-q", *reqs, "gguf", "hf_transfer", "huggingface_hub"])
    os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
    from huggingface_hub import hf_hub_download
    for folder, files in MODELS.items():
        dest = f"{COMFY}/models/{folder}"
        os.makedirs(dest, exist_ok=True)
        for repo, fn in files:
            t = time.time()
            p = hf_hub_download(repo, fn, local_dir=f"{BASE}/dl")
            shutil.move(p, f"{dest}/{os.path.basename(fn)}")
            log(f"downloaded {os.path.basename(fn)} in {time.time() - t:.0f}s")
    shutil.rmtree(f"{BASE}/dl", ignore_errors=True)


def start_comfy():
    logf = open(f"{WORK}/comfy.log", "w")
    proc = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188",
                             "--disable-auto-launch", "--cuda-device", "0"], cwd=COMFY, stdout=logf,
                            stderr=subprocess.STDOUT)
    for _ in range(180):
        try:
            urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=5)
            log("ComfyUI is up")
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("ComfyUI exited; see comfy.log")
            time.sleep(2)
    raise RuntimeError("ComfyUI did not start")


def size_for(w, h):
    r = w / h
    if r > 1.2:
        return 832, 480
    if r < 0.83:
        return 480, 832
    return 640, 640


def workflow(img_name, w, h, seed, prefix):
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "Wan2.2-I2V-A14B-HighNoise-Q4_K_M.gguf"}},
        "2": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "Wan2.2-I2V-A14B-LowNoise-Q4_K_M.gguf"}},
        "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "strength_model": 1.0,
              "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "strength_model": 1.0,
              "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"}},
        "5": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["3", 0], "shift": 5.0}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["4", 0], "shift": 5.0}},
        "7": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                                                     "type": "wan", "device": "default"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": PROMPT}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": NEG}},
        "10": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "11": {"class_type": "LoadImage", "inputs": {"image": img_name}},
        "12": {"class_type": "WanImageToVideo", "inputs": {"positive": ["8", 0], "negative": ["9", 0],
               "vae": ["10", 0], "start_image": ["11", 0], "width": w, "height": h, "length": 81,
               "batch_size": 1}},
        "13": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["5", 0], "add_noise": "enable",
               "noise_seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
               "positive": ["12", 0], "negative": ["12", 1], "latent_image": ["12", 2], "start_at_step": 0,
               "end_at_step": 2, "return_with_leftover_noise": "enable"}},
        "14": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["6", 0], "add_noise": "disable",
               "noise_seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
               "positive": ["12", 0], "negative": ["12", 1], "latent_image": ["13", 0], "start_at_step": 2,
               "end_at_step": 10000, "return_with_leftover_noise": "disable"}},
        "15": {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["10", 0]}},
        "16": {"class_type": "SaveImage", "inputs": {"images": ["15", 0], "filename_prefix": prefix}},
    }


def post(path, data):
    req = urllib.request.Request(f"http://127.0.0.1:8188{path}", data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def get(path):
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:8188{path}", timeout=60).read())


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    sh([sys.executable, "-m", "pip", "install", "-q", "imageio-ffmpeg"])
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_job(job, ff):
    from PIL import Image, ImageStat
    key = job["key"]
    t = time.time()
    raw = f"{BASE}/{key}.src"
    req = urllib.request.Request(job["url"], headers={"User-Agent": "lorevid-hero/1.0"})
    with open(raw, "wb") as f:
        f.write(urllib.request.urlopen(req, timeout=60).read())
    im = Image.open(raw).convert("RGB")
    w, h = size_for(*im.size)
    # cover-crop to the generation size so the model never pads or stretches
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x0, y0 = (im.width - w) // 2, (im.height - h) // 2
    im.crop((x0, y0, x0 + w, y0 + h)).save(f"{COMFY}/input/{key}.png")
    pid = post("/prompt", {"prompt": workflow(f"{key}.png", w, h, job.get("seed", 7), key)})["prompt_id"]
    while True:
        time.sleep(5)
        hist = get(f"/history/{pid}")
        if pid in hist:
            st = hist[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st.get("messages", []))[-1500:])
            if hist[pid].get("outputs"):
                frames = hist[pid]["outputs"]["16"]["images"]
                break
        if time.time() - t > 2400:
            raise RuntimeError("job timed out after 40 min")
    paths = [f"{COMFY}/output/{fr['subfolder']}/{fr['filename']}".replace("//", "/") for fr in frames]
    lst = f"{BASE}/{key}.txt"
    with open(lst, "w") as f:
        f.writelines(f"file '{p}'\nduration 0.0625\n" for p in paths)
    mean = ImageStat.Stat(Image.open(paths[len(paths) // 2]).convert("L")).mean[0]
    if mean < 4:
        raise RuntimeError("black frames (fp16 overflow?)")
    out = f"{WORK}/{key}.mp4"
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-vf", "minterpolate=fps=32:mi_mode=mci:mc_mode=aobmc:vsbmc=1,format=yuv420p",
                    "-c:v", "libx264", "-crf", "15", "-preset", "slow", "-an", out], check=True)
    for p in paths:
        os.remove(p)
    return {"ok": True, "secs": round(time.time() - t), "size": [w, h], "frames": len(paths)}


def main():
    os.makedirs(WORK, exist_ok=True)
    manifest["n_jobs"] = len(JOBS)
    try:
        setup()
        proc = start_comfy()
    except Exception:
        manifest["fatal"] = traceback.format_exc()[-3000:]
        save_manifest()
        raise
    ff = ffmpeg()
    for job in JOBS:
        if time.time() - T0 > 10.5 * 3600:                      # Kaggle sessions stop at 12 h
            manifest["jobs"][job["key"]] = {"ok": False, "error": "session time budget reached"}
            continue
        try:
            manifest["jobs"][job["key"]] = run_job(job, ff)
            log(f"{job['key']}: done {manifest['jobs'][job['key']]}")
        except Exception as e:
            manifest["jobs"][job["key"]] = {"ok": False, "error": str(e)[-1500:]}
            log(f"{job['key']}: FAILED {e}")
            if proc.poll() is not None:                          # ComfyUI died (OOM): restart once and go on
                try:
                    proc = start_comfy()
                except Exception:
                    break
        save_manifest()
    save_manifest()
    proc.terminate()
    shutil.rmtree(f"{COMFY}/output", ignore_errors=True)


main()
