"""Battalion removal, withdrawn units, Master at and reported consumables."""
import struct
import unittest

import fefw_core as core
import fefw_layer as layer
import unit_entries as entries
import class_mastery
from test_unit_entries import fixture, CAI


def _legion_slots(f, at):
    p = f.payload; out = []; i = at + 7
    for _ in range(struct.unpack_from('<H', p, at + 5)[0]):
        if p[i] == 0: out.append(None); i += 1
        else: out.append(struct.unpack_from('<Q', p, i + 9)[0]); i += 17
    return out


class BattalionRemovalTest(unittest.TestCase):
    def _pool(self):
        f = fixture(equipped=True); at = core.party_store(f)[2]
        a, b, c = (core.Legion(0, 12, 0x5678), core.Legion(1, 0, 0x9999),
                   core.Legion(2, 0, 0xAAAA))
        f = core.SaveFile(core.with_legions(f, at, [a, b, c]))
        return f, core.party_store(f)[2]

    def test_unequipped_battalion_leaves_other_slots_in_place(self):
        f, at = self._pool()
        before = _legion_slots(f, at)
        p = bytearray(f.payload)
        self.assertTrue(layer.remove_battalion(p, 1))
        g = core.SaveFile(bytes(p)); at2 = core.party_store(g)[2]
        after = _legion_slots(g, at2)
        self.assertEqual(len(after), len(before))
        self.assertEqual(after[:3], [0x5678, None, 0xAAAA])
        self.assertEqual([l.id for l in core.legions(g, at2)], [0x5678, 0xAAAA])
        self.assertEqual(entries.roster(g)[0][1].legion.id, 0x5678)

    def test_battalion_a_unit_carries_is_refused(self):
        f, _ = self._pool(); p = bytearray(f.payload)
        with self.assertRaises(core.SaveError):
            layer.remove_battalion(p, 0)
        self.assertEqual(bytes(p), bytes(f.payload))


class IdentityLayoutTest(unittest.TestCase):
    def test_identity_byte_two_and_three_accepted_others_rejected(self):
        for value, ok in ((3, True), (2, True), (7, False)):
            f = fixture(); u = f.units()[0]; p = f.payload
            at = p.index(bytes([0, 12, 0, 3, 0, 0, 0, 0, 0, 0, 33]), u.start) + 1
            p[at + 2] = value
            if ok:
                self.assertEqual(entries.roster(core.SaveFile(bytes(p)))[0][1].unit_number, 12)
            else:
                with self.assertRaises(core.SaveError):
                    entries.roster(core.SaveFile(bytes(p)))


class WithdrawnUnitTest(unittest.TestCase):
    def _withdrawn(self):
        f = fixture(((CAI, 12), (core.id_hash('PID_カターニャ'), 13)))
        pool = f.block('UnitPool'); p = f.payload
        # move the second unit into a withdrawn group (5) after the party group
        groups = entries.pool_groups(f)
        (u0, _), (u1, _) = groups[0][3]
        tree = f.tree(); body = bytearray(b'\0')
        for kind, rows in ((4, [u0]), (5, [u1])):
            body.append(kind); body.extend(struct.pack('<H', len(rows)))
            body.extend(bytes(-(pool.start + 4 + len(body)) % 4))
            for u in rows:
                body.extend(tree.copy_object(tree.node_at(u.start), pool.start + 4 + len(body)))
        body.append(255); body.extend(bytes(-(pool.start + 4 + len(body)) % 4))
        return core.SaveFile(tree.splice(tree.node_at(pool.start), pool.start + 4,
                                         pool.end - pool.start - 4, body))

    def test_withdrawn_unit_is_listed_marked_and_restorable(self):
        f = self._withdrawn(); cat = core.id_hash('PID_カターニャ')
        recs = layer.find_units(bytes(f.payload))
        marked = {r.uid: r.withdrawn for r in recs}
        self.assertFalse(marked[CAI]); self.assertTrue(marked[cat])
        self.assertTrue(entries.is_withdrawn(f, cat))
        g = core.SaveFile(entries.revive(f, cat))
        self.assertFalse(entries.is_withdrawn(g, cat))
        self.assertEqual(sorted(gr.unit_number for _, gr in entries.roster(g)), [12, 13])


class CatalogueTest(unittest.TestCase):
    def test_master_at_by_tier(self):
        self.assertEqual(class_mastery.master_at('JID_兵士'), 30)
        self.assertEqual(class_mastery.master_at('JID_剣士'), 60)
        self.assertEqual(class_mastery.master_at('JID_ソードマスター'), 130)
        self.assertEqual(class_mastery.master_at('JID_ザ・ブレイド'), 160)
        self.assertIsNone(class_mastery.master_at('JID_無職'))

    def test_reported_consumables_take_one_slot_each(self):
        for iid in (0x9ab0448d, 0x48c8cbb1, 0xfe7aa113):   # Elixir, Linking Rock, Tactics Manual
            self.assertFalse(layer.stacks(iid))
        self.assertTrue(layer.stacks(0x7bb0502d))           # Manual Crate unchanged


if __name__ == '__main__':
    unittest.main()
