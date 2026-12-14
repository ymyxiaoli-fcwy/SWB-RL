# -*- coding: utf-8 -*-
"""Remaining arena-top collectibles for the seven-class league."""

from __future__ import annotations

import unittest
from pathlib import Path

from swb.db.repository import CardRepository
from swb.engine.card_rules import RuleBook
from swb.engine.commands import PlayCard
from swb.engine.resolution import GameConfig, GameEngine
from swb.engine.state import HandCard, Unit


ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "cards.sqlite3"
RULES = ROOT / "data" / "rules"

COMPLETION_CARD_IDS = ("10924120", "11061110")


def _engine(rulebook: RuleBook, repository: CardRepository) -> GameEngine:
    engine = GameEngine(
        [repository.get(10001110) for _ in range(40)],
        [repository.get(10001110) for _ in range(40)],
        class_a=2,
        class_b=6,
        seed=17,
        rulebook=rulebook,
        card_resolver=repository.get,
        config=GameConfig(validate_invariants=True, max_mana=10),
    )
    engine.reset(seed=17)
    for player in engine.players:
        player.hand.clear()
        player.hand_entity_ids.clear()
        player.board.clear()
    engine.players[0].max_mana = 10
    engine.players[0].mana = 10
    return engine


def _put(engine: GameEngine, card_id: int) -> HandCard:
    definition = engine.card_resolver(card_id)
    card = engine._make_hand_card(definition, engine.state.allocate_entity_id())
    engine.players[0].hand.append(card)
    engine.players[0].hand_entity_ids.append(card.entity_id)
    return card


def _play(engine: GameEngine, card_id: int) -> Unit:
    _put(engine, card_id)
    engine.apply(PlayCard(0, len(engine.players[0].hand) - 1, "normal"))
    return next(
        unit
        for unit in engine.players[0].board
        if isinstance(unit, Unit) and unit.definition.card_id == card_id
    )


class ArenaLeagueCompletionBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rulebook = RuleBook.from_directory(str(RULES))
        cls.repository = CardRepository(str(DATABASE))

    def test_card_ids_are_referenced_as_strings(self) -> None:
        source = Path(__file__).read_text(encoding="utf-8")
        for card_id in COMPLETION_CARD_IDS:
            self.assertIn(f'"{card_id}"', source)

    def test_bertezol_has_keywords_and_three_attacks(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        unit = _play(engine, 10924120)
        for keyword in ("疾驰", "必杀", "守护", "灵气"):
            self.assertTrue(unit.has_keyword(keyword), keyword)
        self.assertEqual(self.rulebook.attacks_per_turn(10924120), 3)
        self.assertEqual(unit.attacks_per_turn, 3)

    def test_earth_harm_worker_last_words_adds_two_evidence(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        unit = _play(engine, 11061110)
        unit.health = 0
        engine._stabilize()
        evidence = [
            card.card_id
            for card in engine.players[0].hand
            if card.card_id == 90001210
        ]
        self.assertEqual(evidence, [90001210, 90001210])


if __name__ == "__main__":
    unittest.main()
