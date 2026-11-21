"""Language adapters."""


def extract(source, package_root=None, excludes=(), proposal=None, lang="python"):
    if lang in {"ts", "js"}:
        from designmap.extract.ts import extract as adapter
    elif lang == "java":
        from designmap.extract.java import extract as adapter
    elif lang == "python":
        from designmap.extract.python import extract as adapter
    else:
        raise ValueError(f"unsupported language: {lang}")
    return adapter(source, package_root, excludes, proposal)
