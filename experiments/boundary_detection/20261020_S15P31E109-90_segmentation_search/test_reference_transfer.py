import unittest
import numpy as np
from reference_transfer import align, eligible_references, transfer_boundaries


class ReferenceTests(unittest.TestCase):
    def test_monotone_identity(self):
        x=np.eye(5);p,c=align(x,x)
        np.testing.assert_array_equal(p,np.c_[np.arange(5),np.arange(5)])
        self.assertEqual(c,0)

    def test_time_stretch_maps_reference(self):
        x=np.repeat(np.eye(4),2,axis=0);y=np.eye(4)
        path,_=align(x,y)
        mapped=transfer_boundaries(path,np.arange(4),[1,2],np.arange(8))
        np.testing.assert_allclose(mapped,[2.5,4.5])

    def test_selection_queries_cannot_use_outer_labels(self):
        items=[dict(id='q',source_group='g'),dict(id='sibling',source_group='g'),dict(id='validation',source_group='h'),dict(id='training',source_group='j')]
        folds=dict(q=1,sibling=1,validation=0,training=2)
        self.assertEqual([i['id'] for i in eligible_references(items[0],items,folds,0)],['training'])


if __name__=='__main__':unittest.main()
