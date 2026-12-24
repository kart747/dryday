"""Dry-day mapping: photos plus marks.json in, map bundle out."""


def build_map(photos_dir, out_dir, **options):
    """See `mapping.reconstruct.build_map`. Imported late so `import mapping` stays cheap."""
    from mapping.reconstruct import build_map as build

    return build(photos_dir, out_dir, **options)
