# W58 tolerance selection:density and frequency interpretation

At fixed1s evaluation,main microF1 rises from51.7533%to52.5832%,but video-macroF1 changes from50.6378%to50.1587%. The unweighted mean of the three pooled-densityF1 scores changes from50.2503%to50.4372%. These are complementary descriptive views,not replacements for the primary1s microF185%target.

Sparse human segments(<2boundaries/minute) loseF1:43.6782%to40.0000%,withTP38to36,FP65to73,and predicted/reference ratio1.4507to1.5352. Dense human segments(>=4/minute) improveF1:50.7042%to53.9474%,TP72to82,FP52to62,ratio0.775to0.9. Middle-densityF1 changes56.3686%to57.3643%. Thus more cuts improve dense coverage while worsening sparse over-splitting. Human density is retained as correct reference detail,not altered to make metrics easier.

At1s,the exact-string frequency recalls are55.1402%,48.0392%,50.4762%for1s-selected versus56.0748%,50.9804%,55.7143%for3s-selected in singleton/2-4/at-least5bins. These are nominal maximum-matching assignments,with independent per-bucket sensitivity ranges in CSV;upper/lower bounds cannot be added. At3s these ranges are wider. Exact strings are not merged semantic classes,and unlabeled predicted cuts do not justify class precision/F1.

At1s evaluation,the paired3s-selected minus1s-selected microF1 difference is0.8299percentage points,with descriptive22-group resampling range[-0.9344,2.6280]points. Both ranges include zero;10,000fixed-selection resamples/seed90 do not remove repeated development exposure or provide independent confirmation.
At3s evaluation,the paired3s-selected minus1s-selected microF1 difference is0.7516percentage points,with descriptive22-group resampling range[-1.8571,3.6738]points. Both ranges include zero;10,000fixed-selection resamples/seed90 do not remove repeated development exposure or provide independent confirmation.

The actual two scene reviews are in the separately published tolerance-selection supplement. A relaxed-tolerance gain near onion cooking is not a primary1s recovery,and a short egg-addition boundary is lost in the other sampled video. Preserve original labels and report precision,recall,micro/video-macro/density-macroF1,FP/minute and cut/reference ratio together. No new detector,encoder/head/API or85%achievement is established here.
