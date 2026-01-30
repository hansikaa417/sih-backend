class AquiferClassifier:
    """
    Classify stations into aquifer types for ALL Indian states
    """

    AQUIFER_PROPERTIES = {
        'alluvial': {
            'specific_yield': 0.20,
            'states': [
                'Punjab', 'Haryana', 'Uttar Pradesh', 'Bihar',
                'Uttarakhand', 'Delhi', 'Chandigarh',
                'Himachal Pradesh', 'Jammu and Kashmir', 'Ladakh',
                'Assam', 'Tripura', 'Manipur', 'Meghalaya',
                'Nagaland', 'Arunachal Pradesh', 'Mizoram', 'Sikkim'
            ]
        },
        'hard_rock': {
            'specific_yield': 0.02,
            'states': [
                'Maharashtra', 'Karnataka', 'Telangana', 'Andhra Pradesh',
                'Tamil Nadu', 'Madhya Pradesh', 'Chhattisgarh', 'Odisha',
                'Jharkhand', 'Rajasthan', 'Gujarat', 'Goa', 'Kerala'
            ]
        },
        'coastal': {
            'specific_yield': 0.15,
            'coastal_districts': {
                'Gujarat': ['Kachchh', 'Jamnagar', 'Porbandar', 'Junagadh', 'Amreli',
                            'Bhavnagar', 'Ahmedabad', 'Bharuch', 'Surat', 'Navsari',
                            'Valsad', 'Dang'],
                'Maharashtra': ['Thane', 'Mumbai Suburban', 'Mumbai', 'Raigad',
                                'Ratnagiri', 'Sindhudurg'],
                'Goa': ['North Goa', 'South Goa'],
                'Karnataka': ['Uttara Kannada', 'Udupi', 'Dakshina Kannada'],
                'Kerala': ['Kasaragod', 'Kannur', 'Kozhikode', 'Malappuram',
                           'Thrissur', 'Ernakulam', 'Alappuzha', 'Kollam',
                           'Thiruvananthapuram'],
                'Tamil Nadu': ['Thiruvallur', 'Chennai', 'Kanchipuram', 'Villupuram',
                               'Cuddalore', 'Nagapattinam', 'Thiruvarur', 'Thanjavur',
                               'Pudukkottai', 'Ramanathapuram', 'Tuticorin',
                               'Tirunelveli', 'Kanyakumari'],
                'Andhra Pradesh': ['Srikakulam', 'Vizianagaram', 'Visakhapatnam',
                                   'East Godavari', 'West Godavari', 'Krishna',
                                   'Guntur', 'Prakasam', 'Nellore'],
                'Odisha': ['Balasore', 'Bhadrak', 'Kendrapara', 'Jagatsinghpur',
                           'Puri', 'Ganjam'],
                'West Bengal': ['South 24 Parganas', 'North 24 Parganas',
                                'Purba Medinipur', 'Howrah', 'Hooghly']
            }
        },
        'mixed': {
            'specific_yield': 0.10
        }
    }

    @staticmethod
    def classify(state, district):
        state = state.strip()
        district = district.strip()

        coastal = AquiferClassifier.AQUIFER_PROPERTIES['coastal']['coastal_districts']
        if state in coastal and district in coastal[state]:
            return 'coastal'

        if state in AquiferClassifier.AQUIFER_PROPERTIES['alluvial']['states']:
            return 'alluvial'

        if state in AquiferClassifier.AQUIFER_PROPERTIES['hard_rock']['states']:
            return 'hard_rock'

        return 'mixed'

    @staticmethod
    def get_specific_yield(aquifer_type):
        return AquiferClassifier.AQUIFER_PROPERTIES.get(
            aquifer_type, {}
        ).get("specific_yield", 0.10)
