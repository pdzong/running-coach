"""Deterministic rolling training-plan generation and adaptation.

Pipeline: season parameters + method -> layout (phases counted back from A race) -> week builder
(content-first frame & ladders) -> constraint rules -> rolling adjustments (adapt) -> expand -> export.
"""
