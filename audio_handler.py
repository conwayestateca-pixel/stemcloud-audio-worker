import base64
import os
import time
import uuid
import requests
import runpod

COMFY_URL = os.environ.get(
    "COMFY_URL", "http://127.0.0.1:8188"
).rstrip("/")

MAX_AUDIO_BYTES = 7 * 1024 * 1024


def handler(job):
    try:
        data = job.get("input", {})
        workflow = data.get("workflow")

        if not isinstance(workflow, dict) or not workflow:
            return {"error": "Missing ComfyUI workflow"}

        for _ in range(120):
            try:
                response = requests.get(
                    f"{COMFY_URL}/system_stats",
                    timeout=5
                )
                if response.ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(2)
        else:
            return {"error": "ComfyUI failed to start"}

        response = requests.post(
            f"{COMFY_URL}/prompt",
            json={
                "prompt": workflow,
                "client_id": str(uuid.uuid4())
            },
            timeout=30
        )

        if not response.ok:
            return {"error": response.text}

        prompt_id = response.json()["prompt_id"]
        deadline = time.monotonic() + 300

        while time.monotonic() < deadline:
            response = requests.get(
                f"{COMFY_URL}/history/{prompt_id}",
                timeout=15
            )
            response.raise_for_status()

            history = response.json().get(prompt_id)

            if not history:
                time.sleep(1)
                continue

            status = history.get("status", {})

            if status.get("status_str") == "error":
                return {
                    "error": "Audio generation failed",
                    "details": status
                }

            audio_files = []

            for output in history.get(
                "outputs", {}
            ).values():
                for items in output.values():
                    if not isinstance(items, list):
                        continue

                    for item in items:
                        if not isinstance(item, dict):
                            continue

                        filename = item.get("filename", "")
                        extension = os.path.splitext(
                            filename
                        )[1].lower()

                        mime_types = {
                            ".wav": "audio/wav",
                            ".mp3": "audio/mpeg",
                            ".flac": "audio/flac",
                            ".ogg": "audio/ogg"
                        }

                        if extension not in mime_types:
                            continue

                        audio = requests.get(
                            f"{COMFY_URL}/view",
                            params={
                                "filename": filename,
                                "subfolder": item.get(
                                    "subfolder", ""
                                ),
                                "type": item.get(
                                    "type", "output"
                                )
                            },
                            timeout=60
                        )
                        audio.raise_for_status()

                        if len(audio.content) > MAX_AUDIO_BYTES:
                            return {
                                "error": "Audio exceeds inline size limit"
                            }

                        audio_files.append({
                            "filename": filename,
                            "mime_type": mime_types[extension],
                            "data": base64.b64encode(
                                audio.content
                            ).decode("ascii")
                        })

            if audio_files:
                return {
                    "status": "success",
                    "audio": audio_files,
                    "prompt_id": prompt_id
                }

            if status.get("completed"):
                return {
                    "error": "Workflow completed but no audio was found"
                }

            time.sleep(1)

        return {"error": "Audio generation timed out"}

    except Exception as error:
        return {"error": str(error)}


runpod.serverless.start({"handler": handler})
