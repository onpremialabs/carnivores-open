"""Image -> 3D with Microsoft TRELLIS 2, through its Gradio app.

TRELLIS 2 needs Linux and a 24 GB NVIDIA GPU, so it is not run here: the
official Hugging Face Space (microsoft/TRELLIS.2) or your own copy of its
app.py on a Linux GPU machine (`python app.py`, then use its URL) does the
work, and this module talks to it with gradio_client.

Steps, as in the app: /preprocess_image (background removal and crop),
/image_to_3d (sampling), /extract_glb (mesh + baked texture). The generated
model stays in the session between the last two calls.
"""
import os
import shutil
import time

DEFAULT_SOURCE = 'microsoft/TRELLIS.2'

# Same defaults as the app's sliders
SAMPLER = dict(ss_guidance_strength=7.5, ss_guidance_rescale=0.7, ss_sampling_steps=12, ss_rescale_t=5.0,
               shape_slat_guidance_strength=7.5, shape_slat_guidance_rescale=0.5,
               shape_slat_sampling_steps=12, shape_slat_rescale_t=3.0,
               tex_slat_guidance_strength=1.0, tex_slat_guidance_rescale=0.0,
               tex_slat_sampling_steps=12, tex_slat_rescale_t=3.0)


def generate(image_path, out_glb, source=DEFAULT_SOURCE, token=None, seed=0, resolution='1024',
             decimation_target=100000, texture_size=1024, log=print):
    """Generates a textured .glb from an image. Returns the path of out_glb.

    source: a Space id ("microsoft/TRELLIS.2") or the URL of a running TRELLIS 2 app.
    token: Hugging Face token (optional; with it the Space's GPU quota is the account's).
    decimation_target / texture_size: lower than the app defaults, the game model
    keeps under 1000 faces and a 256 px texture anyway.
    """
    from gradio_client import Client, handle_file

    log('Conectando con TRELLIS 2 (%s)...' % source)
    client = None
    for attempt in range(3):
        try:
            # The Space may be waking up: be patient with its first answers
            client = Client(source, token=token or None, verbose=False, httpx_kwargs={'timeout': 120})
            break
        except Exception as e:
            if attempt == 2:
                raise RuntimeError('No se pudo conectar con %s: %s' % (source, e))
            log('Sin respuesta (%s), reintentando...' % type(e).__name__)
            time.sleep(10)
    try:
        client.predict(api_name='/start_session')
    except Exception:
        pass  # older versions of the app have no session setup

    log('Quitando el fondo de la imagen...')
    pre = client.predict(handle_file(image_path), api_name='/preprocess_image')
    pre_path = pre['path'] if isinstance(pre, dict) else pre

    try:
        log('Generando el modelo 3D (puede tardar uno o dos minutos)...')
        client.predict(handle_file(pre_path), seed, resolution, *SAMPLER.values(), api_name='/image_to_3d')

        log('Extrayendo la malla texturizada (.glb)...')
        res = client.predict(decimation_target, texture_size, api_name='/extract_glb')
    except Exception as e:
        if 'quota' in str(e).lower():
            raise RuntimeError(
                'Hugging Face no da mas tiempo de GPU gratis sin cuenta (ZeroGPU). '
                'Crea un token gratuito en https://huggingface.co/settings/tokens, pegalo en '
                '"Token HF" y vuelve a generar (con una cuenta PRO la cuota es mayor). '
                'Tambien puedes usar tu propio servidor TRELLIS 2.\n\nMensaje original: %s' % e)
        raise
    glb = res[0] if isinstance(res, (list, tuple)) else res
    glb = glb['path'] if isinstance(glb, dict) else glb

    os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True)
    shutil.copyfile(glb, out_glb)
    pre_copy = os.path.splitext(out_glb)[0] + '_input.png'
    try:
        shutil.copyfile(pre_path, pre_copy)
    except OSError:
        pass
    log('Modelo 3D guardado en %s' % out_glb)
    return out_glb
