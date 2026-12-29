"""Generate a validated preview without changing the user's saved rules."""
import organizer

PRESETS = {
    "日常": (),
    "课程学习": (("课件", "pdf ppt pptx"), ("作业", "doc docx odt"), ("实验数据", "csv xls xlsx")),
    "摄影": (("照片", "jpg jpeg heic avif"), ("后期素材", "tif tiff png")),
}

def preview(name):
    rows = list(PRESETS[name])
    claimed = {'.' + ext for _, text in rows for ext in text.split()}
    for group, extensions in organizer.DEFAULTS.items():
        kept = [ext for ext in extensions if ext not in claimed]
        if kept:
            rows.append((group, ' '.join(kept)))
    return organizer.validate(rows)
