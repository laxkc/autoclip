"""Stage 4 — Scenes: PySceneDetect content detector (docs/03)."""

from __future__ import annotations

from .. import config
from ..library import VideoLibrary
from ..schemas import Scene, SceneList


def run(lib: VideoLibrary, force: bool = False) -> SceneList:
    if lib.scenes.exists() and not force:
        return SceneList.model_validate(lib.read_json(lib.scenes))

    from scenedetect import ContentDetector, detect  # deferred: heavy import

    scene_tuples = detect(
        str(lib.source), ContentDetector(threshold=config.SCENE_THRESHOLD),
    )
    scenes = [Scene(start=s.get_seconds(), end=e.get_seconds())
              for s, e in scene_tuples]

    result = SceneList(threshold=config.SCENE_THRESHOLD, scenes=scenes)
    lib.write_model(lib.scenes, result)
    return result
