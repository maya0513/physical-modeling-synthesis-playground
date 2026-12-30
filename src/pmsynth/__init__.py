"""物理モデリング音源の試作集。

方式ごとにモジュールが分かれている:
- karplus: Karplus-Strong撥弦
- modal: モーダル合成
- waveguide: 導波管の持続音（クラリネット、フルート、擦弦）
- mass_spring: 質量・ばねネットワーク
- fdtd: 有限差分による膜と板
- fit: 微分可能なモーダル適合
"""

from .audio import SAMPLE_RATE, concatenate_with_gaps, midi_to_freq, normalize, write_wav
from .fdtd import fdtd_membrane, fdtd_plate
from .fit import fit_modal, render_modes
from .karplus import karplus_strong
from .mass_spring import mass_spring_membrane, mass_spring_string
from .modal import modal_resonator_bank, modal_synthesis, mode_table
from .waveguide import bowed_string, clarinet, flute

__all__ = [
    "SAMPLE_RATE",
    "bowed_string",
    "clarinet",
    "concatenate_with_gaps",
    "fdtd_membrane",
    "fdtd_plate",
    "fit_modal",
    "flute",
    "karplus_strong",
    "mass_spring_membrane",
    "mass_spring_string",
    "midi_to_freq",
    "modal_resonator_bank",
    "modal_synthesis",
    "mode_table",
    "normalize",
    "render_modes",
    "write_wav",
]
