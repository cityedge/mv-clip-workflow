"""Prepare GPU memory before the pinned LTX reference-image guide encoder.

Only installed in the notebook's private ComfyUI. Sampling, image encoding,
guide positions and conditioning remain the standard LTXVAddGuide behavior.
"""
import logging


class LTX25ColabAddGuide:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "positive": ("CONDITIONING",), "negative": ("CONDITIONING",),
            "vae": ("VAE",), "latent": ("LATENT",), "image": ("IMAGE",),
            "frame_idx": ("INT", {"default": 0, "min": -9999, "max": 9999}),
            "strength": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 1.0}),
        }}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING", "LATENT")
    FUNCTION = "apply"
    CATEGORY = "LTX 2.5 Colab"

    def apply(self, positive, negative, vae, latent, image, frame_idx, strength):
        from comfy import model_management as memory
        from comfy_extras.nodes_lt import LTXVAddGuide

        memory.throw_exception_if_processing_interrupted()
        if vae.device.type != "cpu":
            # A short sampling pass can leave almost all transformer weights on
            # the GPU. Make room before VAE loading itself can OOM: the pinned
            # VAE fallback does not reload weights left on CPU after that failure.
            # Reserve only VAE working space, not all VRAM. The manager adds the
            # missing VAE weight size and offloads only what this budget needs.
            # No model cache reset, direct .to(), or full-model unload is used.
            temporal, width_scale, height_scale = vae.downscale_index_formula
            frames = (image.shape[0] - 1) // temporal * temporal + 1
            height, width = latent["samples"].shape[-2:]
            shape = (1, 3, frames, height * height_scale, width * width_scale)
            estimate = vae.memory_used_encode(shape, vae.vae_dtype)
            # Allow for allocations during model loading as well as encoding.
            workspace = max(2 * 1024**3, int(estimate) + 1024**3)
            logging.info("[LTX25] Preparing reference guide at frame %s: VAE workspace %.0f MiB (weights budgeted separately)", frame_idx, workspace / 1024**2)
            memory.soft_empty_cache(force=True)
            memory.load_models_gpu([vae.patcher], memory_required=workspace,
                                   minimum_memory_required=workspace, force_full_load=True)
        memory.throw_exception_if_processing_interrupted()
        return LTXVAddGuide.execute(positive=positive, negative=negative, vae=vae,
                                   latent=latent, image=image, frame_idx=frame_idx,
                                   strength=strength).result


GUIDE_NODE_CLASS_MAPPINGS = {"LTX25ColabAddGuide": LTX25ColabAddGuide}
GUIDE_NODE_DISPLAY_NAME_MAPPINGS = {"LTX25ColabAddGuide": "LTX 2.5 · Reference image guide"}
