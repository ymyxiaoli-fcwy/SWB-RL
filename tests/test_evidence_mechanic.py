"""Evidence (证据 / Clue) keyword, counts, and consume_evidence.

Regenerate database ability links after this keyword exists:

    python -m swb.db.import_cards

`import_cards` rebuilds the `abilities` catalog from `ABILITY_DEFINITIONS`
and writes `card_abilities` from skill-text keywords via `ABILITY_NAME_MAP`.
`<color=Keyword>证据</color>` then lands on the card. The focused tests below
do not require that rewrite; they construct definitions directly.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from swb.db.import_cards import import_cards
from swb.db.repository import CardDefinition
from swb.engine.abilities import (
    ABILITY_NAME_MAP,
    AbilityKeyword,
    AbilityStatus,
)
from swb.engine.card_rules import (
    ActivationDefinition,
    CardRule,
    RuleBook,
    Trigger,
    _parse_operation,
)
from swb.engine.commands import ActivateAmulet, EndTurn, PlayCard
from swb.engine.listeners import CardListenerDefinition, ListenerZone, SourceRelation
from swb.engine.conditions import EvalContext, evaluate_condition, evaluate_expression
from swb.engine.effects import (
    BoardFilter,
    Condition,
    ConditionType,
    EffectKind,
    EffectOperation,
    ExprType,
    TargetKind,
    ValueExpression,
)
from swb.engine.events import EventType
from swb.engine.origin import CardOrigin
from swb.engine.resolution import GameConfig, GameEngine
from swb.engine.state import Amulet, HandCard, Unit


def _card(card_id: int, **overrides) -> CardDefinition:
    values = {
        "card_id": card_id,
        "card_set_id": 10000,
        "class_id": 6,
        "class_name": "主教",
        "name": f"card-{card_id}",
        "cost": 1,
        "card_type": "护符",
        "attack": None,
        "life": None,
        "keywords": frozenset(),
        "support_level": "basic",
        "is_collectible": True,
    }
    values.update(overrides)
    return CardDefinition(**values)


def _evidence(card_id: int = 90001210, **overrides) -> CardDefinition:
    values = {
        "name": "神域的物证",
        "card_set_id": 90000,
        "keywords": frozenset({"证据", "启动"}),
        "is_collectible": False,
    }
    values.update(overrides)
    return _card(card_id, **values)


def _engine(
    *rules: CardRule,
    activation_defs: dict[int, ActivationDefinition] | None = None,
    listener_defs: dict[int, tuple[CardListenerDefinition, ...]] | None = None,
) -> GameEngine:
    engine = GameEngine(
        [_card(1000 + index, card_type="法术", name=f"deck-{index}") for index in range(40)],
        [_card(2000 + index, card_type="法术", name=f"opp-{index}") for index in range(40)],
        class_a=6,
        class_b=6,
        seed=42,
        rulebook=RuleBook(
            rules,
            activation_defs=activation_defs,
            listener_defs=listener_defs,
        ),
        config=GameConfig(validate_invariants=True),
    )
    engine.reset(seed=42)
    engine.players[0].max_mana = 10
    engine.players[0].mana = 10
    return engine


def _place(
    engine: GameEngine,
    definition: CardDefinition,
    *,
    player_index: int = 0,
) -> Amulet:
    amulet = Amulet(
        definition=definition,
        entity_id=engine.state.allocate_entity_id(),
        entered_turn=engine.turn,
        origin=CardOrigin.DECK,
    )
    engine.players[player_index].board.append(amulet)
    return amulet


def _insert(engine: GameEngine, definition: CardDefinition) -> HandCard:
    hand_card = HandCard(
        definition=definition,
        entity_id=engine.state.allocate_entity_id(),
        origin=CardOrigin.DECK,
    )
    engine.players[0].hand.insert(0, hand_card)
    engine.players[0].hand_entity_ids.insert(0, hand_card.entity_id)
    return hand_card


class EvidenceKeywordTests(unittest.TestCase):
    def test_keyword_alias_and_amulet_has_keyword(self):
        self.assertIs(ABILITY_NAME_MAP["证据"], AbilityKeyword.EVIDENCE)
        self.assertIs(ABILITY_NAME_MAP["Clue"], AbilityKeyword.EVIDENCE)
        self.assertEqual(
            AbilityKeyword.EVIDENCE.value,
            "证据",
        )
        from swb.engine.abilities import ABILITY_REGISTRY

        definition = ABILITY_REGISTRY[AbilityKeyword.EVIDENCE]
        self.assertEqual(definition.status, AbilityStatus.IMPLEMENTED)
        self.assertEqual(definition.events, frozenset())
        self.assertEqual(definition.handler_name, "handle_evidence")

        printed = _evidence()
        amulet = Amulet(definition=printed, entity_id=1)
        self.assertIn(AbilityKeyword.EVIDENCE, amulet.definition.abilities)
        self.assertTrue(amulet.has_keyword("证据"))
        self.assertTrue(amulet.has_keyword("Clue"))
        self.assertTrue(amulet.has_keyword(AbilityKeyword.EVIDENCE))

        explicit = _card(
            11,
            keywords=frozenset(),
            ability_keywords=frozenset({AbilityKeyword.EVIDENCE}),
        )
        explicit_amulet = Amulet(definition=explicit, entity_id=2)
        self.assertTrue(explicit_amulet.has_keyword("证据"))

        plain = Amulet(definition=_card(12, name="普通护符"), entity_id=3)
        self.assertFalse(plain.has_keyword("证据"))
        self.assertFalse(plain.has_keyword("Clue"))

    def test_board_filter_matches_evidence_amulet_via_has_keyword(self):
        evidence = Amulet(definition=_evidence(), entity_id=1)
        plain = Amulet(definition=_card(12, name="普通护符"), entity_id=2)
        follower = Unit.summon(
            _card(13, name="随从", card_type="随从", attack=1, life=1),
            entity_id=3,
        )
        keyword_filter = BoardFilter(keyword="证据")
        clue_filter = BoardFilter(keyword="Clue")
        self.assertTrue(keyword_filter.matches_entity(evidence))
        self.assertTrue(clue_filter.matches_entity(evidence))
        self.assertFalse(keyword_filter.matches_entity(plain))
        self.assertFalse(keyword_filter.matches_entity(follower))

        parsed = _parse_operation(
            {
                "kind": "banish",
                "target": "own_amulet",
                "target_keyword_filter": "Clue",
            },
            "evidence",
            1,
        )
        self.assertEqual(parsed.board_filter.keyword, "证据")
        self.assertTrue(parsed.board_filter.matches_entity(evidence))
        self.assertFalse(parsed.board_filter.matches_entity(plain))


class ConsumeEvidenceTests(unittest.TestCase):
    def test_parse_amount_defaults_to_one_and_rejects_non_positive(self):
        parsed = _parse_operation(
            {"kind": "consume_evidence"},
            "evidence",
            1,
        )
        self.assertIs(parsed.kind, EffectKind.CONSUME_EVIDENCE)
        self.assertEqual(parsed.amount, 1)
        self.assertIs(parsed.target, TargetKind.OWN_LEADER)

        explicit = _parse_operation(
            {"kind": "consume_evidence", "amount": 2, "target": "own_leader"},
            "evidence",
            1,
        )
        self.assertEqual(explicit.amount, 2)
        with self.assertRaises(ValueError):
            _parse_operation(
                {"kind": "consume_evidence", "amount": 0},
                "evidence",
                1,
            )
        with self.assertRaises(ValueError):
            _parse_operation(
                {"kind": "consume_evidence", "target": "enemy_leader"},
                "evidence",
                1,
            )

    def test_activate_evidence_draws_then_banishes_leftmost_self(self):
        source = _evidence(90001210)
        engine = _engine(
            CardRule(
                source.card_id,
                Trigger.ACTIVATE,
                (
                    EffectOperation(EffectKind.DRAW, TargetKind.OWN_LEADER, 1),
                    EffectOperation(
                        EffectKind.CONSUME_EVIDENCE,
                        TargetKind.OWN_LEADER,
                        1,
                    ),
                ),
            ),
            activation_defs={
                source.card_id: ActivationDefinition(source.card_id, cost=1),
            },
        )
        follower = Unit.summon(
            _card(30, name="路人", card_type="随从", attack=1, life=1),
            entity_id=engine.state.allocate_entity_id(),
        )
        engine.players[0].board.append(follower)
        amulet = _place(engine, source)
        later = _place(engine, _evidence(90001211, name="另一份证据"))
        hand_before = len(engine.players[0].hand)

        engine.apply(ActivateAmulet(0, amulet.entity_id))

        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        self.assertEqual(engine.players[0].mana, 9)
        self.assertNotIn(amulet, engine.players[0].board)
        self.assertIn(later, engine.players[0].board)
        self.assertIn(follower, engine.players[0].board)
        self.assertIn(source, engine.players[0].banished)
        self.assertFalse(any(
            card.definition.card_id == source.card_id
            for card in engine.players[0].graveyard
        ))
        self.assertEqual(engine.players[0].evidence_count, 1)
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 1)
        banished = [
            event
            for event in engine.event_history
            if event.type is EventType.CARD_BANISHED
            and event.source_id == amulet.entity_id
        ]
        left = [
            event
            for event in engine.event_history
            if event.type is EventType.ENTITY_LEFT_PLAY
            and event.source_id == amulet.entity_id
        ]
        self.assertEqual(len(banished), 1)
        self.assertEqual(len(left), 1)
        self.assertEqual(left[0].metadata["cause"], "banish")
        self.assertTrue(any("消费证据 1/1" in line for line in engine.logs))

    def test_consume_uses_leftmost_and_stops_when_short(self):
        spell = _card(40, name="审讯", card_type="法术")
        engine = _engine(
            CardRule(
                spell.card_id,
                Trigger.PLAY,
                (
                    EffectOperation(
                        EffectKind.CONSUME_EVIDENCE,
                        TargetKind.OWN_LEADER,
                        3,
                    ),
                ),
            ),
        )
        first = _place(engine, _evidence(41, name="左侧证据"))
        second = _place(engine, _evidence(42, name="右侧证据"))
        opponent = _place(
            engine,
            _evidence(43, name="对手证据"),
            player_index=1,
        )
        earth = _place(
            engine,
            _card(
                44,
                name="土之印",
                keywords=frozenset({"土之印"}),
            ),
        )
        earth.earth_sigil_count = 4
        _insert(engine, spell)

        engine.apply(PlayCard(0, 0))

        self.assertNotIn(first, engine.players[0].board)
        self.assertNotIn(second, engine.players[0].board)
        self.assertIn(earth, engine.players[0].board)
        self.assertEqual(earth.earth_sigil_count, 4)
        self.assertIn(opponent, engine.players[1].board)
        self.assertEqual(engine.players[0].evidence_count, 0)
        self.assertEqual(engine.players[1].evidence_count, 1)
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 0)
        self.assertTrue(any(
            "消费证据 2/3：场上证据不足" in line for line in engine.logs
        ))
        engine.assert_invariants()

    def test_counts_amulets_not_stacks_and_activated_flag_resets(self):
        plain = _card(50, name="普通护符")
        source = _evidence(51)
        engine = _engine(
            CardRule(
                source.card_id,
                Trigger.ACTIVATE,
                (
                    EffectOperation(
                        EffectKind.CONDITIONAL,
                        TargetKind.OWN_LEADER,
                        conditions=(
                            Condition(
                                ConditionType.CONTROLLER_EVIDENCE_ACTIVATED_THIS_TURN_AT_LEAST,
                                value=1,
                            ),
                        ),
                        then_operations=(
                            EffectOperation(
                                EffectKind.DRAW,
                                TargetKind.OWN_LEADER,
                                1,
                            ),
                        ),
                    ),
                ),
            ),
            CardRule(
                52,
                Trigger.ACTIVATE,
                (
                    EffectOperation(EffectKind.DRAW, TargetKind.OWN_LEADER, 1),
                ),
            ),
            activation_defs={
                source.card_id: ActivationDefinition(source.card_id, cost=0),
                52: ActivationDefinition(52, cost=0),
            },
        )
        _place(engine, source)
        _place(engine, _evidence(53, name="第二份证据"))
        _place(engine, plain)
        _place(engine, _evidence(54, name="对手证据"), player_index=1)
        self.assertEqual(engine.players[0].evidence_count, 2)
        self.assertEqual(engine.players[0].earth_sigils, 0)

        context = EvalContext(controller=0, players=engine.players)
        self.assertTrue(evaluate_condition(
            Condition(ConditionType.CONTROLLER_EVIDENCE_AT_LEAST, value=2),
            context,
        ))
        self.assertFalse(evaluate_condition(
            Condition(ConditionType.CONTROLLER_EVIDENCE_AT_LEAST, value=3),
            context,
        ))
        self.assertTrue(evaluate_condition(
            Condition(ConditionType.OPPONENT_EVIDENCE_AT_LEAST, value=1),
            EvalContext(controller=1, players=engine.players),
        ))
        self.assertEqual(
            evaluate_expression(
                ValueExpression(type=ExprType.CONTROLLER_EVIDENCE),
                context,
            ),
            2,
        )
        self.assertEqual(
            evaluate_expression(
                ValueExpression(type=ExprType.OPPONENT_EVIDENCE),
                context,
            ),
            1,
        )
        self.assertFalse(evaluate_condition(
            Condition(
                ConditionType.CONTROLLER_EVIDENCE_ACTIVATED_THIS_TURN_AT_LEAST,
                value=1,
            ),
            context,
        ))

        hand_before = len(engine.players[0].hand)
        evidence = next(
            entity
            for entity in engine.players[0].board
            if entity.definition.card_id == source.card_id
        )
        engine.apply(ActivateAmulet(0, evidence.entity_id))
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 1)
        self.assertEqual(engine.players[0].amulets_activated_this_turn, 1)
        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        self.assertTrue(evaluate_condition(
            Condition(
                ConditionType.CONTROLLER_EVIDENCE_ACTIVATED_THIS_TURN_AT_LEAST,
                value=1,
            ),
            EvalContext(controller=0, players=engine.players),
        ))
        self.assertFalse(evaluate_condition(
            Condition(
                ConditionType.CONTROLLER_EVIDENCE_ACTIVATED_THIS_TURN_AT_LEAST,
                value=2,
            ),
            EvalContext(controller=0, players=engine.players),
        ))

        other = _place(engine, _card(52, name="普通策动", keywords=frozenset({"启动"})))
        engine.apply(ActivateAmulet(0, other.entity_id))
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 1)
        self.assertEqual(engine.players[0].amulets_activated_this_turn, 2)
        self.assertTrue(evaluate_condition(
            Condition(
                ConditionType.CONTROLLER_AMULETS_ACTIVATED_THIS_TURN_AT_LEAST,
                value=2,
            ),
            EvalContext(controller=0, players=engine.players),
        ))
        self.assertFalse(evaluate_condition(
            Condition(
                ConditionType.CONTROLLER_AMULETS_ACTIVATED_THIS_TURN_AT_LEAST,
                value=3,
            ),
            EvalContext(controller=0, players=engine.players),
        ))

        engine.players[1].evidence_amulets_activated_this_turn = 4
        engine.players[1].amulets_activated_this_turn = 4
        engine.apply(EndTurn(0))
        self.assertEqual(engine.players[0].evidence_amulets_activated_this_turn, 0)
        self.assertEqual(engine.players[1].evidence_amulets_activated_this_turn, 0)
        self.assertEqual(engine.players[0].amulets_activated_this_turn, 0)
        self.assertEqual(engine.players[1].amulets_activated_this_turn, 0)
        engine.assert_invariants()

    def test_self_banish_heals_and_destroy_only_fires_leave(self):
        follower = _card(81, name="离场者", card_type="随从", attack=1, life=1)
        amulet_def = _card(80, name="自放逐", keywords=frozenset({"启动"}))
        engine = _engine(
            CardRule(
                80,
                Trigger.ACTIVATE,
                (EffectOperation(EffectKind.BANISH, TargetKind.SELF),),
            ),
            activation_defs={80: ActivationDefinition(80, cost=0)},
            listener_defs={
                80: (
                    CardListenerDefinition(
                        card_id=80,
                        zone=ListenerZone.BOARD,
                        event=EventType.CARD_BANISHED,
                        operations=(
                            EffectOperation(
                                EffectKind.HEAL_LEADER,
                                TargetKind.OWN_LEADER,
                                2,
                            ),
                        ),
                        source_relation=SourceRelation.SELF,
                    ),
                ),
                81: (
                    CardListenerDefinition(
                        card_id=81,
                        zone=ListenerZone.BOARD,
                        event=EventType.ENTITY_LEFT_PLAY,
                        operations=(
                            EffectOperation(
                                EffectKind.DRAW,
                                TargetKind.OWN_LEADER,
                                1,
                            ),
                        ),
                        source_relation=SourceRelation.SELF,
                    ),
                ),
            },
        )
        unit = Unit.summon(
            follower,
            entity_id=engine.state.allocate_entity_id(),
        )
        engine.players[0].board.append(unit)
        amulet = _place(engine, amulet_def)
        engine.players[0].health = 10
        hand_before = len(engine.players[0].hand)
        unit.health = 0
        engine._stabilize()
        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        self.assertEqual(engine.players[0].health, 10)
        self.assertNotIn(unit, engine.players[0].board)

        engine.apply(ActivateAmulet(0, amulet.entity_id))
        self.assertNotIn(amulet, engine.players[0].board)
        self.assertEqual(engine.players[0].health, 12)
        self.assertEqual(len(engine.players[0].hand), hand_before + 1)
        engine.assert_invariants()


class EvidenceImportTests(unittest.TestCase):
    def test_import_maps_printed_evidence_keyword_into_card_abilities(self):
        card = {
            "card_id": 90001210,
            "base_card_id": 90001210,
            "card_set_id": 90000,
            "class": 6,
            "rarity": 1,
            "type": 2,
            "cost": 1,
            "atk": None,
            "life": None,
            "is_evolution": False,
            "name_chs": "神域的物证",
            "name_cht": "神域的物證",
            "name_eng": "Divine Evidence",
            "name_jpn": "神域の物証",
            "name_kor": "신역의 물증",
            "skill_texts": [
                {
                    "key": "SD_90001210_01",
                    "text_chs": (
                        "【<color=Keyword>证据</color>】"
                        "<hr>费用1【<color=Keyword>启动</color>】抽取1张卡牌。"
                        "使自己的战场上的证据-1。"
                    ),
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "cards.json"
            database = Path(directory) / "cards.sqlite3"
            source.write_text(
                json.dumps([card], ensure_ascii=False),
                encoding="utf-8",
            )
            import_cards(source, database)
            with closing(sqlite3.connect(database)) as connection:
                abilities = dict(connection.execute(
                    "SELECT keyword, status FROM abilities"
                ))
                self.assertEqual(abilities["证据"], "implemented")
                rows = connection.execute(
                    """
                    SELECT ability_keyword, raw_keyword
                    FROM card_abilities
                    WHERE card_id = 90001210
                    ORDER BY ability_keyword
                    """
                ).fetchall()
        self.assertIn(("证据", "证据"), rows)
        self.assertIn(("策动", "启动"), rows)


if __name__ == "__main__":
    unittest.main()
