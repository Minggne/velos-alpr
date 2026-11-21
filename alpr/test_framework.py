from fast_alpr import ALPR

alpr = ALPR(
    detector_model="yolo-v9-t-384-license-plate-end2end",
    ocr_model="cct-xs-v2-global-model",
)

alpr_results = alpr.predict("data/test/test1.jpg")
print(alpr_results)