"""Optional LTX 2.5 Conv VAE decoding with wider temporal context.

The notebook installs this module only into its private ComfyUI instance.
Spatial blending is delegated to the pinned standard node; temporal overlaps
keep the preceding tile instead of averaging independent decoder restarts.
"""


def temporal_windows(length):
    if length < 1:
        raise ValueError("Empty video latent")
    starts = range(0, length - 4, 4) if length > 8 else (0,)
    for start in starts:
        count = min(8, length - start)
        skip = 25 if start else 0
        yield start, count, skip, start * 8 + skip


class LTX25ColabTiledDecode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"samples": ("LATENT",), "vae": ("VAE",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "decode"
    CATEGORY = "LTX 2.5 Colab"

    def decode(self, samples, vae):
        from nodes import VAEDecodeTiled
        from comfy.model_management import throw_exception_if_processing_interrupted

        latent = samples["samples"]
        if (latent.ndim != 5 or latent.shape[0] != 1 or latent.shape[1] != 128
                or vae.temporal_compression_decode() != 8 or vae.spacial_compression_decode() != 32):
            raise ValueError("This decoder requires a single LTX 2.5 video latent (128 channels, 8x32x32 compression)")
        total = latent.shape[2] * 8 - 7
        decoder = VAEDecodeTiled()
        result, written = None, 0
        for start, count, skip, destination in temporal_windows(latent.shape[2]):
            throw_exception_if_processing_interrupted()
            chunk = {"samples": latent[:, :, start:start + count]}
            # At most eight latent frames: the standard decoder only tiles space.
            images = decoder.decode(vae, chunk, tile_size=512, overlap=64,
                                    temporal_size=64, temporal_overlap=8)[0]
            expected = count * 8 - 7
            if images.shape[0] != expected or destination != written:
                raise RuntimeError("Unexpected LTX decoded frame range")
            if result is None:
                result = images.new_empty((total, *images.shape[1:]))
            keep = expected - skip
            result[destination:destination + keep].copy_(images[skip:])
            written += keep
            del images, chunk
        if written != total:
            raise RuntimeError("Incomplete LTX decoded video")
        return (result,)


NODE_CLASS_MAPPINGS = {"LTX25ColabTiledDecode": LTX25ColabTiledDecode}
NODE_DISPLAY_NAME_MAPPINGS = {"LTX25ColabTiledDecode": "LTX 2.5 · Memory-saving decode"}
