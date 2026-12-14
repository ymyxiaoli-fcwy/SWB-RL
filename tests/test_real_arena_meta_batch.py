# -*- coding: utf-8 -*-
"""Arena lists that the locked popular decks do not contain.

The nine collectible ids below are referenced as strings so coverage
discovery can see them.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from swb.db.repository import CardRepository
from swb.engine.commands import BeginFusion, Choose, EndTurn, Evolve, PlayCard, SuperEvolve
from swb.engine.card_rules import RuleBook
from swb.engine.resolution import GameConfig, GameEngine
from swb.engine.state import (
    DeathCause,
    DestroyedFollowerRecord,
    FollowerEntryRecord,
    HandCard,
    Unit,
)


ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "cards.sqlite3"
RULES = ROOT / "data" / "rules"

ARENA_CARD_IDS = (
    "10931110",
    "10931310",
    "10932110",
    "10932310",
    "10933110",
    "10933310",
    "10934110",
    "10954110",
    "10954120",
)


def _engine(rulebook: RuleBook, repository: CardRepository) -> GameEngine:
    engine = GameEngine(
        [repository.get(10001110) for _ in range(40)],
        [repository.get(10001110) for _ in range(40)],
        class_a=3,
        class_b=5,
        seed=13,
        rulebook=rulebook,
        card_resolver=repository.get,
        config=GameConfig(validate_invariants=True, max_mana=10),
    )
    engine.reset(seed=13)
    for player in engine.players:
        player.hand.clear()
        player.hand_entity_ids.clear()
        player.board.clear()
    engine.players[0].max_mana = 10
    engine.players[0].mana = 10
    return engine


def _put(engine: GameEngine, card_id: int) -> HandCard:
    definition = engine.card_resolver(card_id)
    card = engine._make_hand_card(
        definition,
        engine.state.allocate_entity_id(),
    )
    engine.players[0].hand.append(card)
    engine.players[0].hand_entity_ids.append(card.entity_id)
    return card


def _play(engine: GameEngine, card_id: int, mode_id: str = "normal") -> None:
    _put(engine, card_id)
    engine.apply(PlayCard(0, len(engine.players[0].hand) - 1, mode_id))


def _subjects(engine: GameEngine) -> list[Unit]:
    return [
        unit
        for unit in engine.players[0].board
        if isinstance(unit, Unit) and unit.definition.card_id == 10931110
    ]


def _enable_evolution(engine: GameEngine) -> None:
    player = engine.players[0]
    player.turns_started = engine.config.evolution_unlock_turn
    player.evolution_points = 1
    player.evolved_this_turn = False


def _enable_super_evolution(engine: GameEngine) -> None:
    player = engine.players[0]
    player.turns_started = engine.config.first_player_super_evolution_unlock_turn
    player.super_evolution_points = 1
    player.super_evolved_this_turn = False


def _choose_entity(engine: GameEngine, entity_id: int) -> None:
    engine.apply(Choose(0, f"entity:{entity_id}"))


class ArenaMetaBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rulebook = RuleBook.from_directory(str(RULES))
        cls.repository = CardRepository(str(DATABASE))

    def test_card_ids_are_referenced_as_strings(self) -> None:
        source = Path(__file__).read_text(encoding="utf-8")
        for card_id in ARENA_CARD_IDS:
            self.assertIn(f'"{card_id}"', source)

    def test_subject_rushes_and_buffs_after_five_other_entries(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        definition = self.repository.get(10931110)
        engine.state.follower_entries.extend(
            FollowerEntryRecord(
                definition=definition,
                owner=0,
                entry_sequence=index,
                entered_turn=1,
                entry_cause="test",
            )
            for index in range(1, 6)
        )
        engine.state._next_follower_entry_sequence = 6
        _play(engine, 10931110)
        subject = _subjects(engine)[-1]
        self.assertTrue(subject.has_keyword("突进"))
        self.assertEqual((subject.attack, subject.health), (5, 5))

        short = _engine(self.rulebook, self.repository)
        short.state.follower_entries.extend(
            FollowerEntryRecord(
                definition=definition,
                owner=0,
                entry_sequence=index,
                entered_turn=1,
                entry_cause="test",
            )
            for index in range(1, 5)
        )
        short.state._next_follower_entry_sequence = 5
        _play(short, 10931110)
        plain = _subjects(short)[-1]
        self.assertEqual((plain.attack, plain.health), (2, 2))

    def test_overreaction_adds_three_truth_summons(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        _play(engine, 10931310)
        added = [
            card.card_id
            for card in engine.players[0].hand
            if card.card_id == 10031320
        ]
        self.assertEqual(added, [10031320, 10031320, 10031320])

    def test_researcher_summons_two_or_three_with_ward(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        engine.players[0].mana = 7
        _play(engine, 10932110)
        subjects = _subjects(engine)
        self.assertEqual(len(subjects), 2)
        self.assertFalse(any(unit.has_keyword("守护") for unit in subjects))

        enhanced = _engine(self.rulebook, self.repository)
        _play(enhanced, 10932110, "enhance_8")
        enhanced_subjects = _subjects(enhanced)
        self.assertEqual(len(enhanced_subjects), 3)
        self.assertTrue(all(unit.has_keyword("守护") for unit in enhanced_subjects))

    def test_researcher_evolve_gives_bane_to_one_subject(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        engine.players[0].mana = 7
        _play(engine, 10932110)
        researcher = next(
            unit for unit in engine.players[0].board
            if unit.definition.card_id == 10932110
        )
        _enable_evolution(engine)
        engine.apply(Evolve(0, researcher.entity_id))
        target = _subjects(engine)[0]
        _choose_entity(engine, target.entity_id)
        self.assertTrue(target.has_keyword("必杀"))
        self.assertFalse(_subjects(engine)[1].has_keyword("必杀"))

    def test_humane_love_buffs_the_summon_and_the_hand_copy(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        _play(engine, 10932310)
        subject = _subjects(engine)[0]
        self.assertEqual(subject.attack, 3)
        added = next(
            card for card in engine.players[0].hand
            if card.card_id == 10931110
        )
        self.assertEqual(added.attack, 3)

    def test_talented_lady_draws_and_summons(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        deck_before = len(engine.players[0].deck)
        _play(engine, 10933110)
        self.assertEqual(len(engine.players[0].deck), deck_before - 2)
        self.assertEqual(len(_subjects(engine)), 1)

    def test_une_hits_a_random_enemy_twice(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        enemy = engine._summon_follower_to_board(
            1,
            self.repository.get(10001110),
            summon_cause="test",
        )
        assert enemy is not None
        enemy.max_health = 20
        enemy.health = 20
        _play(engine, 10933310)
        self.assertEqual(len(_subjects(engine)), 1)
        self.assertEqual(enemy.health, 6)

    def test_sephie_fusion_spends_two_play_points(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        engine.players[0].mana = 2
        sephie = _put(engine, 10934110)
        material = _put(engine, 10001110)
        engine.apply(BeginFusion(0, sephie.entity_id))
        engine.apply(Choose(0, f"hand:{material.entity_id}"))
        engine.apply(Choose(0, "fusion:confirm"))
        self.assertEqual(engine.players[0].mana, 0)
        self.assertEqual(len(_subjects(engine)), 1)

        broke = _engine(self.rulebook, self.repository)
        broke.players[0].mana = 1
        broke_sephie = _put(broke, 10934110)
        broke_material = _put(broke, 10001110)
        broke.apply(BeginFusion(0, broke_sephie.entity_id))
        broke.apply(Choose(0, f"hand:{broke_material.entity_id}"))
        broke.apply(Choose(0, "fusion:confirm"))
        self.assertEqual(broke.players[0].mana, 1)
        self.assertEqual(_subjects(broke), [])

    def test_sephie_crest_gives_storm_once_per_turn(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        _play(engine, 10934110)
        sephie = next(
            unit for unit in engine.players[0].board
            if unit.definition.card_id == 10934110
        )
        self.assertFalse(sephie.has_keyword("疾驰"))
        _enable_super_evolution(engine)
        engine.apply(SuperEvolve(0, sephie.entity_id))
        self.assertTrue(
            any(
                emblem.definition.emblem_id == "sephie_maven_convict"
                for emblem in engine.players[0].emblems
            )
        )
        engine.players[0].mana = 10
        _play(engine, 10931110)
        _play(engine, 10931110)
        entered = _subjects(engine)[-2:]
        self.assertEqual(
            [unit.has_keyword("疾驰") for unit in entered],
            [True, False],
        )

    def test_istandede_reanimates_and_crest_clears_last_words(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        fodder = self.repository.get(10931110)
        engine.state.destroyed_followers.extend(
            DestroyedFollowerRecord(
                fodder,
                0,
                index,
                DeathCause.COMBAT,
                destroyed_turn=engine.turn,
            )
            for index in range(1, 4)
        )
        engine.state._next_death_sequence = 4
        enemy = engine._summon_follower_to_board(
            1,
            self.repository.get(10001110),
            summon_cause="test",
        )
        assert enemy is not None
        enemy.max_health = 5
        enemy.health = 5
        _play(engine, 10954110)
        self.assertEqual(len(_subjects(engine)), 3)
        self.assertEqual(enemy.health, 3)
        istandede = next(
            unit for unit in engine.players[0].board
            if unit.definition.card_id == 10954110
        )
        self.assertFalse(istandede.has_keyword("谢幕曲"))
        last_words = _subjects(engine)[0]
        last_words.add_keyword("谢幕曲")
        _enable_super_evolution(engine)
        engine.apply(SuperEvolve(0, istandede.entity_id))
        engine.apply(EndTurn(0))
        self.assertNotIn(last_words, engine.players[0].board)
        self.assertNotIn(enemy, engine.players[1].board)

    def test_garottad_mode_and_hand_discount(self) -> None:
        engine = _engine(self.rulebook, self.repository)
        enemy = engine._summon_follower_to_board(
            1,
            self.repository.get(10001110),
            summon_cause="test",
        )
        assert enemy is not None
        _play(engine, 10954120)
        engine.apply(Choose(0, "choose_one:storm"))
        garottad = next(
            unit for unit in engine.players[0].board
            if unit.definition.card_id == 10954120
        )
        self.assertTrue(garottad.has_keyword("疾驰"))
        self.assertFalse(garottad.has_keyword("守护"))
        self.assertEqual(engine.players[0].health, 18)

        ward = _engine(self.rulebook, self.repository)
        ward_enemy = ward._summon_follower_to_board(
            1,
            self.repository.get(10001110),
            summon_cause="test",
        )
        assert ward_enemy is not None
        ward_enemy.max_health = 10
        ward_enemy.health = 10
        _play(ward, 10954120)
        ward.apply(Choose(0, "choose_one:ward"))
        ward_unit = next(
            unit for unit in ward.players[0].board
            if unit.definition.card_id == 10954120
        )
        self.assertTrue(ward_unit.has_keyword("守护"))
        self.assertEqual(ward_enemy.health, 2)

        waiting = _engine(self.rulebook, self.repository)
        waiting.players[0].health = 12
        card = _put(waiting, 10954120)
        self.assertEqual(card.current_cost, 8)
        waiting.apply(EndTurn(0))
        self.assertEqual(card.current_cost, 7)
        healthy = _engine(self.rulebook, self.repository)
        healthy.players[0].health = 13
        held = _put(healthy, 10954120)
        healthy.apply(EndTurn(0))
        self.assertEqual(held.current_cost, 8)


if __name__ == "__main__":
    unittest.main()
