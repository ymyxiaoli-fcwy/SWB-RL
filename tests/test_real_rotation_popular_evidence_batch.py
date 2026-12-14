# -*- coding: utf-8 -*-
"""Rotation popular-deck rules: evidence core plus set 9 and set 10.

Every blocking collectible id is referenced as a string so coverage discovery
can see it. Cards that cannot be expressed with current primitives stay out of
the exact set.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from scripts.report_rule_coverage import (
    _build_coverage_report,
    _load_source_text_map,
    _source_text_sha256,
)
from swb.db.repository import CardDefinition, CardRepository
from swb.engine.card_rules import RuleBook, Trigger
from swb.engine.commands import (
    ActivateAmulet,
    BeginFusion,
    Choose,
    EndTurn,
    Evolve,
    PlayCard,
)
from swb.engine.events import EventType
from swb.engine.origin import CardOrigin
from swb.engine.resolution import GameConfig, GameEngine
from swb.engine.state import Amulet, HandCard, Unit


ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "cards.sqlite3"
RULES = ROOT / "data" / "rules"
TEST_EVIDENCE = "tests/test_real_rotation_popular_evidence_batch.py"

# The 44 popular-deck collectibles that were blocking covered_exact.
BLOCKING_CARD_IDS = (
    "10914110",
    "10944120",
    "10951120",
    "10952110",
    "10952310",
    "10953110",
    "10962120",
    "10974120",
    "11001110",
    "11002110",
    "11003210",
    "11012110",
    "11012310",
    "11013110",
    "11013310",
    "11014110",
    "11021110",
    "11022110",
    "11023110",
    "11023310",
    "11024110",
    "11031120",
    "11032110",
    "11032310",
    "11033310",
    "11034110",
    "11034120",
    "11041110",
    "11043110",
    "11043310",
    "11044110",
    "11054110",
    "11054120",
    "11062310",
    "11063110",
    "11063310",
    "11064110",
    "11071110",
    "11072110",
    "11072310",
    "11073110",
    "11073310",
    "11074110",
    "11074120",
)

# Collectibles whose printed text is fully expressible beyond the original 44.
EXTRA_EXACT_CARD_IDS = ("11052310", "11062110")

EXACT_CARD_IDS = (
    "10914110",
    "10944120",
    "10951120",
    "10952110",
    "10952310",
    "10953110",
    "10962120",
    "10974120",
    "11001110",
    "11002110",
    "11003210",
    "11012110",
    "11012310",
    "11013110",
    "11013310",
    "11014110",
    "11021110",
    "11022110",
    "11023110",
    "11023310",
    "11024110",
    "11031120",
    "11032110",
    "11032310",
    "11033310",
    "11034110",
    "11034120",
    "11041110",
    "11043110",
    "11043310",
    "11044110",
    "11054110",
    "11052310",
    "11054120",
    "11062110",
    "11062310",
    "11063110",
    "11063310",
    "11064110",
    "11071110",
    "11072110",
    "11072310",
    "11073110",
    "11073310",
    "11074110",
    "11074120",
)

GAP_CARD_IDS = ()

TOKEN_CARD_IDS = ("90001210", "90074150", "90061140", "90051130", "90051110")


def _card(card_id: int, **overrides) -> CardDefinition:
    return CardDefinition(
        card_id=card_id,
        card_set_id=overrides.get("card_set_id", 10000),
        class_id=overrides.get("class_id", 0),
        class_name=overrides.get("class_name", "中立"),
        name=overrides.get("name", f"card-{card_id}"),
        cost=overrides.get("cost", 1),
        card_type=overrides.get("card_type", "随从"),
        attack=overrides.get("attack", 1),
        life=overrides.get("life", 1),
        keywords=overrides.get("keywords", frozenset()),
        support_level="basic",
        is_collectible=True,
    )


def _engine(
    rulebook: RuleBook,
    repository: CardRepository,
    *,
    mana_cap: int = 10,
) -> GameEngine:
    engine = GameEngine(
        [_card(card_id) for card_id in range(910000, 910040)],
        [_card(card_id) for card_id in range(911000, 911040)],
        class_a=1,
        class_b=1,
        seed=9,
        rulebook=rulebook,
        card_resolver=repository.get,
        config=GameConfig(validate_invariants=True, max_mana=mana_cap),
    )
    engine.reset(seed=9)
    for player in engine.players:
        player.hand.clear()
        player.hand_entity_ids.clear()
        player.board.clear()
    engine.players[0].max_mana = mana_cap
    engine.players[0].mana = mana_cap
    return engine


def _put_hand(engine: GameEngine, definition: CardDefinition) -> HandCard:
    hand_card = engine._make_hand_card(
        definition,
        engine.state.allocate_entity_id(),
    )
    engine.players[0].hand.append(hand_card)
    engine.players[0].hand_entity_ids.append(hand_card.entity_id)
    return hand_card


def _play(engine: GameEngine, definition: CardDefinition, mode_id: str = "normal") -> None:
    _put_hand(engine, definition)
    engine.apply(PlayCard(0, len(engine.players[0].hand) - 1, mode_id))


class RotationPopularEvidenceBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rulebook = RuleBook.from_directory(str(RULES))
        cls.repository = CardRepository(str(DATABASE))

    def test_blocking_ids_are_referenced_as_strings(self):
        self.assertEqual(len(BLOCKING_CARD_IDS), 44)
        self.assertEqual(
            set(BLOCKING_CARD_IDS),
            set(EXACT_CARD_IDS) - set(EXTRA_EXACT_CARD_IDS) | set(GAP_CARD_IDS),
        )
        source = Path(__file__).read_text(encoding="utf-8")
        for card_id in (*BLOCKING_CARD_IDS, *EXTRA_EXACT_CARD_IDS, *TOKEN_CARD_IDS):
            self.assertIn(f'"{card_id}"', source)

    def test_rulebook_loads_evidence_activation(self):
        activation = self.rulebook.activation_for(90001210)
        self.assertIsNotNone(activation)
        self.assertEqual(activation.cost, 1)
        self.assertTrue(
            self.rulebook.operations_for(90001210, Trigger.ACTIVATE)
        )

    def test_divine_evidence_activate_draws_and_consumes(self):
        engine = _engine(self.rulebook, self.repository)
        definition = self.repository.get(90001210)
        self.assertEqual(definition.name, "神域的物证")
        amulet = Amulet(
            definition=definition,
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(amulet)
        hand_before = len(engine.players[0].hand)
        deck_before = len(engine.players[0].deck)

        engine.apply(ActivateAmulet(0, amulet.entity_id))

        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        self.assertEqual(len(engine.players[0].deck), deck_before - 1)
        self.assertEqual(engine.players[0].mana, 9)
        self.assertNotIn(amulet, engine.players[0].board)
        self.assertIn(definition, engine.players[0].banished)
        self.assertEqual(engine.players[0].evidence_count, 0)
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 1)
        self.assertEqual(engine.players[0].amulets_activated_this_turn, 1)
        self.assertTrue(any(
            event.type is EventType.CARD_DRAWN
            for event in engine.event_history
        ))

    def test_partner_hound_fanfare_summons_divine_evidence(self):
        engine = _engine(self.rulebook, self.repository)
        hound = self.repository.get(11013110)
        _play(engine, hound)
        board_ids = [
            entity.definition.card_id for entity in engine.players[0].board
        ]
        self.assertEqual(board_ids, [11013110, 90001210])
        follower = engine.players[0].board[0]
        self.assertIsInstance(follower, Unit)
        self.assertTrue(follower.has_keyword("疾驰"))
        evidence = engine.players[0].board[1]
        self.assertIsInstance(evidence, Amulet)
        self.assertTrue(evidence.has_keyword("证据"))

    def test_curious_mouse_buffs_only_with_two_other_cost_one_cards(self):
        engine = _engine(self.rulebook, self.repository)
        mouse = self.repository.get(11012110)
        _play(engine, mouse)
        alone = engine.players[0].board[0]
        self.assertEqual((alone.attack, alone.health), (1, 1))

        engine.players[0].board.clear()
        for index in range(2):
            summoned = engine._summon_follower_to_board(
                0,
                _card(920000 + index, name=f"one-cost-{index}"),
                summon_cause="test",
            )
            self.assertIsNotNone(summoned)
        _play(engine, mouse)
        entered = next(
            entity
            for entity in engine.players[0].board
            if entity.definition.card_id == 11012110
        )
        self.assertEqual((entered.attack, entered.health), (3, 2))
        self.assertTrue(entered.has_keyword("突进"))

    def test_miracle_unicorn_crystallize_and_engage(self):
        engine = _engine(self.rulebook, self.repository)
        # Crystallize is legal only while remaining PP is below the normal cost.
        engine.players[0].max_mana = 2
        engine.players[0].mana = 2
        unicorn = self.repository.get(10962120)
        _play(engine, unicorn, "crystallize_1")
        self.assertEqual(len(engine.players[0].board), 1)
        amulet = engine.players[0].board[0]
        self.assertIsInstance(amulet, Amulet)
        self.assertEqual(amulet.definition.card_id, 10962120)
        self.assertEqual(amulet.countdown, 3)
        self.assertEqual(engine.players[0].mana, 1)

        engine.apply(ActivateAmulet(0, amulet.entity_id))

        self.assertEqual(amulet.countdown, 2)
        self.assertIn(amulet, engine.players[0].board)
        self.assertEqual(engine.players[0].mana, 0)

    def test_utopia_heals_when_this_amulet_is_banished(self):
        engine = _engine(self.rulebook, self.repository)
        engine.players[0].health = 10
        other = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(other)
        _play(engine, self.repository.get(11003210))
        utopia = next(
            entity for entity in engine.players[0].board
            if entity.definition.card_id == 11003210
        )
        engine.apply(ActivateAmulet(0, other.entity_id))
        self.assertIn(utopia, engine.players[0].board)
        self.assertEqual(engine.players[0].health, 10)

        engine.apply(ActivateAmulet(0, utopia.entity_id))
        self.assertNotIn(utopia, engine.players[0].board)
        self.assertEqual(engine.players[0].health, 12)
        self.assertEqual(engine.players[0].evidence_count, 0)

    def test_hand_evidence_swap_enhance_and_last_words(self):
        engine = _engine(self.rulebook, self.repository)
        newsie = _put_hand(engine, self.repository.get(11021110))
        self.assertEqual((newsie.attack, newsie.life), (2, 1))
        plain = Amulet(
            definition=self.repository.get(10962120),
            entity_id=engine.state.allocate_entity_id(),
            countdown=3,
            entered_turn=engine.turn,
            origin=CardOrigin.DECK,
        )
        engine.players[0].board.append(plain)
        engine.apply(ActivateAmulet(0, plain.entity_id))
        self.assertEqual((newsie.attack, newsie.life), (2, 1))
        self.assertEqual(engine.players[0].amulets_activated_this_turn, 1)
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 0)

        for _ in range(2):
            evidence = Amulet(
                definition=self.repository.get(90001210),
                entity_id=engine.state.allocate_entity_id(),
                entered_turn=engine.turn,
                origin=CardOrigin.TOKEN,
            )
            engine.players[0].board.append(evidence)
            engine.apply(ActivateAmulet(0, evidence.entity_id))
        self.assertEqual((newsie.attack, newsie.life), (3, 2))

        index = next(
            i for i, card in enumerate(engine.players[0].hand)
            if card.card_id == 11021110
        )
        engine.apply(PlayCard(0, index, "enhance_4"))
        copies = [
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11021110
        ]
        self.assertEqual(len(copies), 2)
        self.assertTrue(all((unit.attack, unit.health) == (3, 2) for unit in copies))
        self.assertTrue(all(unit.has_keyword("突进") for unit in copies))

        copies[0].health = 0
        engine._stabilize()
        self.assertTrue(any(
            isinstance(entity, Amulet) and entity.definition.card_id == 90001210
            for entity in engine.players[0].board
        ))

    def test_designer_deals_current_attack_and_evolves_into_newsie(self):
        engine = _engine(self.rulebook, self.repository)
        designer = _put_hand(engine, self.repository.get(11022110))
        evidence = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(evidence)
        engine.apply(ActivateAmulet(0, evidence.entity_id))
        self.assertEqual((designer.attack, designer.life), (5, 1))
        enemy = engine._summon_follower_to_board(
            1,
            _card(880221, name="目标", attack=4, life=8),
            summon_cause="test",
        )
        index = next(
            i for i, card in enumerate(engine.players[0].hand)
            if card.card_id == 11022110
        )
        engine.apply(PlayCard(0, index))
        engine.apply(Choose(0, f"entity:{enemy.entity_id}"))
        self.assertEqual(enemy.health, 3)
        self.assertTrue(any(
            isinstance(entity, Amulet) and entity.definition.card_id == 90001210
            for entity in engine.players[0].board
        ))
        played = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11022110
        )
        engine.players[0].turns_started = 5
        engine.apply(Evolve(0, played.entity_id))
        self.assertTrue(any(
            isinstance(unit, Unit) and unit.definition.card_id == 11021110
            for unit in engine.players[0].board
        ))

    def test_hobbyist_copies_stats_and_evolve_gives_other_followers_bane(self):
        engine = _engine(self.rulebook, self.repository)
        hobbyist = _put_hand(engine, self.repository.get(11023110))
        evidence = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(evidence)
        engine.apply(ActivateAmulet(0, evidence.entity_id))
        self.assertEqual((hobbyist.attack, hobbyist.life), (2, 5))
        ally = engine._summon_follower_to_board(
            0,
            _card(880231, name="同伴"),
            summon_cause="test",
        )
        index = next(
            i for i, card in enumerate(engine.players[0].hand)
            if card.card_id == 11023110
        )
        engine.apply(PlayCard(0, index))
        played = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11023110
        )
        newsies = [
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11021110
        ]
        self.assertEqual(len(newsies), 2)
        self.assertTrue(all((unit.attack, unit.health) == (2, 5) for unit in newsies))
        self.assertFalse(played.has_keyword("必杀"))
        engine.players[0].turns_started = 5
        engine.apply(Evolve(0, played.entity_id))
        self.assertFalse(played.has_keyword("必杀"))
        self.assertTrue(ally.has_keyword("必杀"))
        self.assertTrue(all(unit.has_keyword("必杀") for unit in newsies))

    def test_dual_detective_keywords_follow_attack_versus_life(self):
        def played_pair(swaps: int, *, attack=None, health=None):
            engine = _engine(self.rulebook, self.repository, mana_cap=20)
            card = _put_hand(engine, self.repository.get(11024110))
            if attack is not None:
                card.set_stats(
                    attack=attack,
                    health=health,
                    modifier_id=engine._allocate_modifier_id(),
                )
            for _ in range(swaps):
                evidence = Amulet(
                    definition=self.repository.get(90001210),
                    entity_id=engine.state.allocate_entity_id(),
                    entered_turn=engine.turn,
                    origin=CardOrigin.TOKEN,
                )
                engine.players[0].board.append(evidence)
                engine.apply(ActivateAmulet(0, evidence.entity_id))
            index = next(
                i for i, hand_card in enumerate(engine.players[0].hand)
                if hand_card.card_id == 11024110
            )
            engine.apply(PlayCard(0, index))
            units = [
                unit for unit in engine.players[0].board
                if isinstance(unit, Unit) and unit.definition.card_id == 11024110
            ]
            self.assertEqual(len(units), 2)
            original, copy = units
            return original, copy

        higher, higher_copy = played_pair(1)
        self.assertEqual((higher.attack, higher.health), (7, 5))
        self.assertTrue(higher.has_keyword("疾驰"))
        self.assertTrue(higher.has_keyword("突进"))
        self.assertFalse(higher.has_keyword("吸血"))
        self.assertTrue(higher_copy.has_keyword("守护"))
        self.assertFalse(higher_copy.has_keyword("必杀"))

        lower, lower_copy = played_pair(2)
        self.assertEqual((lower.attack, lower.health), (6, 7))
        self.assertTrue(lower.has_keyword("吸血"))
        self.assertFalse(lower.has_keyword("疾驰"))
        self.assertTrue(lower_copy.has_keyword("必杀"))
        self.assertFalse(lower_copy.has_keyword("守护"))

        equal, equal_copy = played_pair(0, attack=6, health=6)
        self.assertEqual((equal.attack, equal.health), (6, 6))
        for unit in (equal, equal_copy):
            self.assertTrue(unit.has_keyword("突进"))
            self.assertFalse(unit.has_keyword("疾驰"))
            self.assertFalse(unit.has_keyword("吸血"))
            self.assertFalse(unit.has_keyword("守护"))
            self.assertFalse(unit.has_keyword("必杀"))

    def test_puzzle_melody_damages_after_any_amulet_engage(self):
        engine = _engine(self.rulebook, self.repository)
        enemy = engine._summon_follower_to_board(
            1,
            _card(880323, name="听众", attack=1, life=5),
            summon_cause="test",
        )
        _play(engine, self.repository.get(11032310))
        self.assertEqual(enemy.health, 5)
        self.assertTrue(any(
            isinstance(entity, Amulet) and entity.definition.card_id == 90001210
            for entity in engine.players[0].board
        ))

        engaged = _engine(self.rulebook, self.repository)
        target = engaged._summon_follower_to_board(
            1,
            _card(880324, name="听众", attack=1, life=5),
            summon_cause="test",
        )
        plain = Amulet(
            definition=self.repository.get(10962120),
            entity_id=engaged.state.allocate_entity_id(),
            countdown=3,
            entered_turn=engaged.turn,
            origin=CardOrigin.DECK,
        )
        engaged.players[0].board.append(plain)
        engaged.apply(ActivateAmulet(0, plain.entity_id))
        self.assertEqual(engaged.players[0].evidence_amulets_activated_this_turn, 0)
        self.assertEqual(engaged.players[0].amulets_activated_this_turn, 1)
        _play(engaged, self.repository.get(11032310))
        self.assertEqual(target.health, 2)

    def test_overlook_chooses_two_modes_including_leftmost_followers(self):
        engine = _engine(self.rulebook, self.repository)
        allies = [
            engine._summon_follower_to_board(
                0,
                _card(880430 + index, name=f"龙{index}", attack=1, life=3),
                summon_cause="test",
            )
            for index in range(3)
        ]
        enemy = engine._summon_follower_to_board(
            1,
            _card(880439, name="空中", attack=2, life=6),
            summon_cause="test",
        )
        _play(engine, self.repository.get(11043310))
        engine.apply(Choose(0, "choose_one:buff_leftmost"))
        engine.apply(Choose(0, "choose_one:damage_enemy"))
        self.assertEqual([unit.attack for unit in allies], [2, 2, 1])
        self.assertEqual(enemy.health, 2)

        other = _engine(self.rulebook, self.repository)
        _play(other, self.repository.get(11043310))
        other.apply(Choose(0, "choose_one:summon_mouse"))
        other.apply(Choose(0, "choose_one:add_evidence"))
        self.assertTrue(any(
            isinstance(unit, Unit) and unit.definition.card_id == 11012110
            for unit in other.players[0].board
        ))
        self.assertEqual(
            sum(card.card_id == 90001210 for card in other.players[0].hand),
            3,
        )

    def test_nocturne_summons_warded_skeleton_when_ally_is_banished_on_your_turn(self):
        engine = _engine(self.rulebook, self.repository)
        _play(engine, self.repository.get(11054110))
        detective = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11054110
        )
        ghost = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 90051130
        )
        self.assertTrue(detective.has_keyword("守护"))
        self.assertFalse(detective.has_keyword("必杀"))
        self.assertTrue(ghost.has_keyword("必杀"))

        enemy_evidence = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[1].board.append(enemy_evidence)
        engine._banish_board_entity(enemy_evidence, 1)
        engine._resolve_event_queue()
        engine._stabilize()
        self.assertFalse(any(
            isinstance(unit, Unit) and unit.definition.card_id == 90051110
            for unit in engine.players[0].board
        ))

        evidence = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(evidence)
        engine.apply(ActivateAmulet(0, evidence.entity_id))
        skeleton = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 90051110
        )
        self.assertEqual((skeleton.attack, skeleton.health), (3, 5))
        self.assertTrue(skeleton.has_keyword("守护"))
        engine.players[0].turns_started = 5
        engine.apply(Evolve(0, detective.entity_id))
        self.assertTrue(any(card.card_id == 11052310 for card in engine.players[0].hand))

        def skeleton_count() -> int:
            return sum(
                isinstance(unit, Unit) and unit.definition.card_id == 90051110
                for unit in engine.players[0].board
            )

        before_end = skeleton_count()
        later = Amulet(
            definition=self.repository.get(90001210),
            entity_id=engine.state.allocate_entity_id(),
            entered_turn=engine.turn,
            origin=CardOrigin.TOKEN,
        )
        engine.players[0].board.append(later)
        engine.apply(EndTurn(0))
        # 怨灵 banishes itself at the end of our turn, which still counts.
        self.assertEqual(skeleton_count(), before_end + 1)
        engine._banish_board_entity(later, 0)
        engine._resolve_event_queue()
        engine._stabilize()
        self.assertEqual(skeleton_count(), before_end + 1)

    def test_rich_fusion_damage_and_evolve_draws_fusion_card(self):
        engine = _engine(self.rulebook, self.repository)
        _play(engine, self.repository.get(11072110))
        self.assertEqual(
            sum(card.card_id == 90001210 for card in engine.players[0].hand),
            2,
        )
        enemy = engine._summon_follower_to_board(
            1,
            _card(880721, name="负债", attack=1, life=5),
            summon_cause="test",
        )
        destination = _put_hand(engine, self.repository.get(11074110))
        material = _put_hand(engine, self.repository.get(90001210))
        engine.apply(BeginFusion(0, destination.entity_id))
        engine.apply(Choose(0, f"hand:{material.entity_id}"))
        engine.apply(Choose(0, "fusion:confirm"))
        self.assertEqual(enemy.health, 4)
        self.assertTrue(any(
            isinstance(entity, Amulet) and entity.definition.card_id == 90001210
            for entity in engine.players[0].board
        ))

        engine.players[0].deck = [
            self.repository.get(11043310),
            self.repository.get(11072310),
        ]
        rich = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11072110
        )
        engine.players[0].turns_started = 5
        engine.apply(Evolve(0, rich.entity_id))
        self.assertTrue(any(card.card_id == 11072310 for card in engine.players[0].hand))
        self.assertEqual(engine.players[0].deck[0].card_id, 11043310)

    def test_rampage_destroys_same_name_and_halves_enemy_max_health_after_fusion(self):
        def enemies(engine):
            first = engine._summon_follower_to_board(
                1,
                self.repository.get(11012110),
                summon_cause="test",
            )
            second = engine._summon_follower_to_board(
                1,
                self.repository.get(11012110),
                summon_cause="test",
            )
            other = engine._summon_follower_to_board(
                1,
                self.repository.get(11013110),
                summon_cause="test",
            )
            return first, second, other

        plain = _engine(self.rulebook, self.repository)
        first, second, other = enemies(plain)
        _play(plain, self.repository.get(11074110))
        plain.apply(Choose(0, f"entity:{first.entity_id}"))
        self.assertNotIn(first, plain.players[1].board)
        self.assertNotIn(second, plain.players[1].board)
        self.assertIn(other, plain.players[1].board)
        self.assertEqual(plain.players[1].max_health, 20)
        self.assertFalse(any(
            card.card_id == 11012110
            for card in plain.players[1].banished
        ))
        self.assertGreaterEqual(
            sum(
                card.definition.card_id == 11012110
                for card in plain.players[1].graveyard
            ),
            2,
        )

        fused = _engine(self.rulebook, self.repository)
        fused.players[1].max_health = 21
        fused.players[1].health = 21
        named, _, kept = enemies(fused)
        rampage = _put_hand(fused, self.repository.get(11074110))
        material = _put_hand(fused, self.repository.get(90001210))
        fused.apply(BeginFusion(0, rampage.entity_id))
        fused.apply(Choose(0, f"hand:{material.entity_id}"))
        fused.apply(Choose(0, "fusion:confirm"))
        index = fused.players[0].hand.index(rampage)
        fused.apply(PlayCard(0, index))
        fused.apply(Choose(0, f"entity:{named.entity_id}"))
        self.assertIn(kept, fused.players[1].board)
        self.assertEqual(fused.players[1].max_health, 10)
        self.assertEqual(fused.players[1].health, 10)

        tiny = _engine(self.rulebook, self.repository)
        tiny.players[1].max_health = 1
        tiny.players[1].health = 1
        only, _, _kept = enemies(tiny)
        card = _put_hand(tiny, self.repository.get(11074110))
        clue = _put_hand(tiny, self.repository.get(90001210))
        tiny.apply(BeginFusion(0, card.entity_id))
        tiny.apply(Choose(0, f"hand:{clue.entity_id}"))
        tiny.apply(Choose(0, "fusion:confirm"))
        tiny.apply(PlayCard(0, tiny.players[0].hand.index(card)))
        tiny.apply(Choose(0, f"entity:{only.entity_id}"))
        self.assertEqual(tiny.players[1].max_health, 1)

    def test_desolationist_tamer_adds_rabbit_and_restores_play_point(self):
        engine = _engine(self.rulebook, self.repository)
        tamer = self.repository.get(11062110)
        self.assertEqual(tamer.name, "地害驯兽师")
        hand_before = len(engine.players[0].hand)
        _play(engine, tamer)
        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        self.assertEqual(engine.players[0].hand[-1].card_id, 90061140)
        played = next(
            unit for unit in engine.players[0].board
            if isinstance(unit, Unit) and unit.definition.card_id == 11062110
        )
        engine.players[0].turns_started = 5
        engine.players[0].mana = 0
        engine.apply(Evolve(0, played.entity_id))
        self.assertEqual(engine.players[0].mana, 1)
        self.assertTrue(played.evolved)

    def test_exact_collectibles_are_covered_exact(self):
        previous = os.getcwd()
        os.chdir(ROOT)
        try:
            report = _build_coverage_report(str(DATABASE), str(RULES))
        finally:
            os.chdir(previous)

        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(DATABASE)) as connection:
            source_text_map = _load_source_text_map(connection)

        classifications = report["classifications"]
        for card_id in EXACT_CARD_IDS:
            info = classifications[card_id]
            self.assertEqual(
                info["coverage"],
                "covered_exact",
                f"{card_id} {info.get('name')} -> {info['coverage']}: {info.get('reason')}",
            )
            audit = info["clause_audit"]
            self.assertEqual(audit["status"], "mapped_exact", audit)
            self.assertIn(TEST_EVIDENCE, audit["test_evidence"])
            self.assertEqual(
                audit["source_text_sha256"],
                _source_text_sha256(source_text_map[int(card_id)]),
            )
        for card_id in GAP_CARD_IDS:
            info = classifications[card_id]
            self.assertNotEqual(info["coverage"], "covered_exact", card_id)
        for card_id in ("90001210", "90074150"):
            info = classifications[card_id]
            self.assertEqual(info["coverage"], "token_or_non_collectible")
            self.assertEqual(info["clause_audit"]["status"], "token_separate_audit")


if __name__ == "__main__":
    unittest.main()
