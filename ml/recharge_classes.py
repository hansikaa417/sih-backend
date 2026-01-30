# --- Required Classes for Loading Pickle Models ---

class AquiferClassifier:
    AQUIFER_PROPERTIES = {
        'alluvial': {
            'specific_yield': 0.20,
            'states': ['Punjab', 'Haryana', 'Uttar Pradesh', 'Bihar',
                       'Uttarakhand', 'Delhi', 'Chandigarh', 'Himachal Pradesh',
                       'Jammu and Kashmir', 'Ladakh', 'Assam', 'Tripura',
                       'Manipur', 'Meghalaya', 'Nagaland', 'Arunachal Pradesh',
                       'Mizoram', 'Sikkim']
        },
        'hard_rock': {
            'specific_yield': 0.02,
            'states': ['Maharashtra', 'Karnataka', 'Telangana', 'Andhra Pradesh',
                       'Tamil Nadu', 'Madhya Pradesh', 'Chhattisgarh', 'Odisha',
                       'Jharkhand', 'Rajasthan', 'Gujarat', 'Goa', 'Kerala']
        },
        'coastal': {
            'specific_yield': 0.15,
        },
        'mixed': {
            'specific_yield': 0.10
        }
    }

    @staticmethod
    def classify(state, district):
        for aquifer, props in AquiferClassifier.AQUIFER_PROPERTIES.items():
            if state in props.get("states", []):
                return aquifer
        return "mixed"

    @staticmethod
    def get_specific_yield(aquifer_type):
        return AquiferClassifier.AQUIFER_PROPERTIES.get(aquifer_type, {}).get("specific_yield", 0.15)

# ---------------------------------------------------------
# Feature builder for RechargeModel.predict()
# ---------------------------------------------------------

def get_recharge_features(gwl, aquifer_type, state=None, district=None, rainfall=0, et=0):
    """
    Builds the minimal feature dictionary required by RechargeModel.predict().
    Modify if you later add more features.
    """

    return {
        "state": state,
        "district": district,
        "gwl": gwl,               # groundwater level
        "rainfall": rainfall,     # default 0 unless you have real data
        "et": et,                 # evapotranspiration
        "aquifer_type": aquifer_type
    }
