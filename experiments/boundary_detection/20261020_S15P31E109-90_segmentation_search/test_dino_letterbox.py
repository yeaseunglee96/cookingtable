import unittest
import numpy as np
from PIL import Image
from dino_letterbox_features import letterbox,processor_matches


class LetterboxTests(unittest.TestCase):
    def test_processor_tuple_json_list_representation_is_equivalent(self):
        self.assertTrue(processor_matches({'mean':(.485,.456,.406),'resize':{'shortest_edge':256}},{'mean':[.485,.456,.406],'resize':{'shortest_edge':256}}))

    def test_real_processor_value_or_missing_field_is_rejected(self):
        self.assertFalse(processor_matches({'mean':(.485,.456,.406)},{'mean':[.484,.456,.406]}))
        self.assertFalse(processor_matches({'crop':True},{'crop':True,'resize':False}))

    def test_wide_image_keeps_both_colored_edges(self):
        x=np.zeros((90,160,3),np.uint8);x[:,:40]=[255,0,0];x[:,120:]=[0,255,0]
        out,g=letterbox(Image.fromarray(x));a=np.asarray(out)
        self.assertEqual((g['resized_width'],g['resized_height']),(224,126));np.testing.assert_array_equal(a[g['top']+63,1],[255,0,0]);np.testing.assert_array_equal(a[g['top']+63,-2],[0,255,0])
        self.assertTrue(np.all(a[:g['top']]==[124,116,104]))

    def test_tall_image_keeps_top_and_bottom(self):
        x=np.zeros((160,90,3),np.uint8);x[:40]=[255,0,0];x[120:]=[0,0,255]
        out,g=letterbox(Image.fromarray(x));a=np.asarray(out)
        self.assertEqual((g['resized_width'],g['resized_height']),(126,224));np.testing.assert_array_equal(a[1,112],[255,0,0]);np.testing.assert_array_equal(a[-2,112],[0,0,255])
        self.assertTrue(np.all(a[:,:g['left']]==[124,116,104]))

    def test_square_image_retains_corner_markers(self):
        x=np.zeros((224,224,3),np.uint8);x[0,0]=[255,0,0];x[-1,-1]=[0,255,0]
        out,g=letterbox(Image.fromarray(x));np.testing.assert_array_equal(np.asarray(out),x);self.assertEqual((g['left'],g['top']),(0,0))

    def test_thin_image_has_positive_extent(self):
        out,g=letterbox(Image.new('RGB',(1,1000)));self.assertEqual(g['resized_width'],1);self.assertEqual(out.size,(224,224))


if __name__=='__main__':unittest.main()
