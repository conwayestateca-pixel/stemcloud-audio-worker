FROM runpod/worker-comfyui:5.10.0-base

RUN test -f /handler.py && test -d /comfyui

RUN mv /handler.py /original_handler.py

COPY audio_handler.py /handler.py

RUN python -m py_compile /handler.py

CMD ["/start.sh"]
