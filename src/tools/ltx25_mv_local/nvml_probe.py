"""Optional fast GPU memory sampling for Windows MV Local Studio."""


def nvml_reader():
    """Use the system driver for light sampling. Fall back to the normal recorder."""
    import atexit
    import ctypes as ct

    class Memory(ct.Structure):
        _fields_ = [(k, ct.c_ulonglong) for k in ('total', 'free', 'used')]

    try:
        nv = ct.WinDLL('nvml.dll', winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        if nv.nvmlInit_v2():
            return None
        atexit.register(nv.nvmlShutdown)
        count = ct.c_uint()
        if nv.nvmlDeviceGetCount_v2(ct.byref(count)) or not count.value:
            return None
        devices = [ct.c_void_p() for _ in range(count.value)]
        for index, device in enumerate(devices):
            if nv.nvmlDeviceGetHandleByIndex_v2(index, ct.byref(device)):
                return None
        read = nv.nvmlDeviceGetMemoryInfo
    except (OSError, AttributeError):
        return None

    def sample():
        info = Memory()
        total = 0
        for device in devices:
            if read(device, ct.byref(info)):
                return None
            total += info.used
        return total / 1024**2

    return sample if sample() is not None else None
