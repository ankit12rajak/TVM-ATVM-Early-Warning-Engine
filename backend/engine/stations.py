"""Demo station list for every state and union territory of India.
Coordinates are approximate station locations.

ATVMs (Automatic Ticket Vending Machines) sit at railway stations, TVMs
(token / smart-card vending machines) at metro stations. Replace with the real
machine register (id, station, state, lat/lon) when available.
States and UTs without a railway (Sikkim, Ladakh, Lakshadweep, Andaman and Nicobar,
Dadra and Nagar Haveli and Daman and Diu) have no machines.
"""

STATES = {
    # code: (name, map centre lat, lon) - every state and union territory of India
    "AP": ("Andhra Pradesh", 15.9, 79.7),
    "AR": ("Arunachal Pradesh", 28.2, 94.7),
    "AS": ("Assam", 26.2, 92.9),
    "BR": ("Bihar", 25.9, 85.3),
    "CT": ("Chhattisgarh", 21.3, 81.9),
    "GA": ("Goa", 15.4, 74.0),
    "GJ": ("Gujarat", 22.3, 71.2),
    "HR": ("Haryana", 29.1, 76.1),
    "HP": ("Himachal Pradesh", 31.9, 77.2),
    "JH": ("Jharkhand", 23.6, 85.3),
    "KA": ("Karnataka", 15.3, 75.7),
    "KL": ("Kerala", 10.5, 76.3),
    "MP": ("Madhya Pradesh", 23.5, 78.5),
    "MH": ("Maharashtra", 19.5, 75.7),
    "MN": ("Manipur", 24.7, 93.9),
    "ML": ("Meghalaya", 25.5, 91.4),
    "MZ": ("Mizoram", 23.2, 92.9),
    "NL": ("Nagaland", 26.1, 94.6),
    "OD": ("Odisha", 20.5, 84.4),
    "PB": ("Punjab", 31.0, 75.4),
    "RJ": ("Rajasthan", 26.6, 73.8),
    "SK": ("Sikkim", 27.5, 88.5),
    "TN": ("Tamil Nadu", 11.1, 78.7),
    "TG": ("Telangana", 17.9, 79.0),
    "TR": ("Tripura", 23.8, 91.6),
    "UP": ("Uttar Pradesh", 27.0, 80.9),
    "UK": ("Uttarakhand", 30.1, 79.0),
    "WB": ("West Bengal", 23.8, 87.9),
    "AN": ("Andaman and Nicobar Islands", 11.7, 92.7),
    "CH": ("Chandigarh", 30.73, 76.78),
    "DH": ("Dadra and Nagar Haveli and Daman and Diu", 20.4, 72.9),
    "DL": ("Delhi", 28.65, 77.2),
    "JK": ("Jammu and Kashmir", 33.6, 75.0),
    "LA": ("Ladakh", 34.2, 77.6),
    "LD": ("Lakshadweep", 10.6, 72.6),
    "PY": ("Puducherry", 11.9, 79.8),
}

STATE_NAMES = {k: v[0] for k, v in STATES.items()}

# code, name, line, lat, lon, footfall factor (0.5 quiet .. 2.0 very busy), kind, state
STATIONS = [
    # ================= Maharashtra (Mumbai) =================
    # Western Railway
    ("CCG", "Churchgate", "Western", 18.9353, 72.8270, 1.6, "ATVM", "MH"),
    ("MEL", "Marine Lines", "Western", 18.9447, 72.8236, 0.8, "ATVM", "MH"),
    ("BCT", "Mumbai Central", "Western", 18.9690, 72.8194, 1.3, "ATVM", "MH"),
    ("DDR", "Dadar", "Western/Central", 19.0186, 72.8430, 2.0, "ATVM", "MH"),
    ("BA", "Bandra", "Western", 19.0544, 72.8406, 1.5, "ATVM", "MH"),
    ("ADH", "Andheri", "Western", 19.1197, 72.8464, 2.0, "ATVM", "MH"),
    ("GMN", "Goregaon", "Western", 19.1646, 72.8493, 1.2, "ATVM", "MH"),
    ("MDD", "Malad", "Western", 19.1871, 72.8487, 1.3, "ATVM", "MH"),
    ("BVI", "Borivali", "Western", 19.2290, 72.8573, 1.7, "ATVM", "MH"),
    # Central Railway
    ("CSMT", "Chhatrapati Shivaji Maharaj Terminus", "Central", 18.9398, 72.8355, 2.0, "ATVM", "MH"),
    ("BY", "Byculla", "Central", 18.9790, 72.8330, 0.9, "ATVM", "MH"),
    ("SIN", "Sion", "Central", 19.0470, 72.8630, 0.9, "ATVM", "MH"),
    ("CLA", "Kurla", "Central/Harbour", 19.0656, 72.8790, 1.8, "ATVM", "MH"),
    ("GC", "Ghatkopar", "Central", 19.0860, 72.9081, 1.6, "ATVM", "MH"),
    ("VK", "Vikhroli", "Central", 19.1110, 72.9280, 0.9, "ATVM", "MH"),
    ("MLND", "Mulund", "Central", 19.1717, 72.9560, 1.1, "ATVM", "MH"),
    ("TNA", "Thane", "Central", 19.1860, 72.9757, 2.0, "ATVM", "MH"),
    ("DI", "Dombivli", "Central", 19.2183, 73.0868, 1.5, "ATVM", "MH"),
    ("KYN", "Kalyan", "Central", 19.2354, 73.1299, 1.7, "ATVM", "MH"),
    # Harbour line
    ("CMBR", "Chembur", "Harbour", 19.0623, 72.9005, 0.9, "ATVM", "MH"),
    ("VSH", "Vashi", "Harbour", 19.0631, 72.9989, 1.2, "ATVM", "MH"),
    ("PNVL", "Panvel", "Harbour", 18.9910, 73.1210, 1.1, "ATVM", "MH"),
    # Mumbai Metro Line 1 (Versova - Ghatkopar)
    ("M1-VER", "Versova Metro", "Metro Line 1", 19.1310, 72.8197, 1.0, "TVM", "MH"),
    ("M1-DNN", "D N Nagar Metro", "Metro Line 1", 19.1243, 72.8317, 0.9, "TVM", "MH"),
    ("M1-AND", "Andheri Metro", "Metro Line 1", 19.1206, 72.8484, 1.8, "TVM", "MH"),
    ("M1-WEH", "Western Express Highway Metro", "Metro Line 1", 19.1158, 72.8563, 1.2, "TVM", "MH"),
    ("M1-CHK", "Chakala Metro", "Metro Line 1", 19.1112, 72.8622, 1.0, "TVM", "MH"),
    ("M1-MRL", "Marol Naka Metro", "Metro Line 1", 19.1087, 72.8794, 1.1, "TVM", "MH"),
    ("M1-SKN", "Saki Naka Metro", "Metro Line 1", 19.1036, 72.8879, 1.0, "TVM", "MH"),
    ("M1-ASL", "Asalpha Metro", "Metro Line 1", 19.0952, 72.8975, 0.7, "TVM", "MH"),
    ("M1-GHK", "Ghatkopar Metro", "Metro Line 1", 19.0866, 72.9089, 1.6, "TVM", "MH"),

    # ================= West Bengal =================
    # Kolkata terminals and Sealdah section
    ("HWH", "Howrah Junction", "Eastern Railway", 22.5839, 88.3428, 2.0, "ATVM", "WB"),
    ("SDAH", "Sealdah", "Eastern Railway", 22.5678, 88.3709, 2.0, "ATVM", "WB"),
    ("KOAA", "Kolkata (Chitpur)", "Eastern Railway", 22.6017, 88.3842, 0.9, "ATVM", "WB"),
    ("BNXR", "Bidhannagar Road", "Eastern Railway", 22.5850, 88.3936, 1.4, "ATVM", "WB"),
    ("DDJ", "Dum Dum Junction", "Eastern Railway", 22.6227, 88.4185, 1.8, "ATVM", "WB"),
    ("BRP", "Barrackpore", "Eastern Railway", 22.7640, 88.3770, 1.2, "ATVM", "WB"),
    ("NH", "Naihati Junction", "Eastern Railway", 22.8920, 88.4220, 1.1, "ATVM", "WB"),
    ("KYI", "Kalyani", "Eastern Railway", 22.9755, 88.4300, 0.8, "ATVM", "WB"),
    ("BT", "Barasat Junction", "Eastern Railway", 22.7230, 88.4810, 1.3, "ATVM", "WB"),
    ("KNJ", "Krishnanagar City", "Eastern Railway", 23.4040, 88.4920, 0.8, "ATVM", "WB"),
    # Sealdah South
    ("BLN", "Ballygunge Junction", "Eastern Railway (South)", 22.5280, 88.3680, 1.2, "ATVM", "WB"),
    ("SPR", "Sonarpur Junction", "Eastern Railway (South)", 22.4430, 88.4290, 0.9, "ATVM", "WB"),
    ("BRJ", "Baruipur Junction", "Eastern Railway (South)", 22.3570, 88.4330, 0.8, "ATVM", "WB"),
    # Howrah main line
    ("BEQ", "Belur", "Eastern Railway (Howrah)", 22.6340, 88.3390, 0.8, "ATVM", "WB"),
    ("SRP", "Serampore", "Eastern Railway (Howrah)", 22.7530, 88.3420, 1.0, "ATVM", "WB"),
    ("BDC", "Bandel Junction", "Eastern Railway (Howrah)", 22.9208, 88.3820, 1.1, "ATVM", "WB"),
    ("BWN", "Bardhaman Junction", "Eastern Railway (Howrah)", 23.2490, 87.8690, 1.3, "ATVM", "WB"),
    ("DGR", "Durgapur", "Eastern Railway (Asansol)", 23.4940, 87.3170, 1.0, "ATVM", "WB"),
    ("ASN", "Asansol Junction", "Eastern Railway (Asansol)", 23.6890, 86.9750, 1.3, "ATVM", "WB"),
    # South Eastern Railway
    ("SRC", "Santragachi Junction", "South Eastern Railway", 22.5810, 88.2810, 1.1, "ATVM", "WB"),
    ("SHM", "Shalimar", "South Eastern Railway", 22.5605, 88.3170, 0.7, "ATVM", "WB"),
    ("KGP", "Kharagpur Junction", "South Eastern Railway", 22.3390, 87.3250, 1.2, "ATVM", "WB"),
    ("MDN", "Midnapore", "South Eastern Railway", 22.4250, 87.3200, 0.8, "ATVM", "WB"),
    ("HLZ", "Haldia", "South Eastern Railway", 22.0600, 88.0700, 0.6, "ATVM", "WB"),
    # North Bengal
    ("MLDT", "Malda Town", "Eastern Railway (Malda)", 25.0000, 88.1330, 0.9, "ATVM", "WB"),
    ("NJP", "New Jalpaiguri", "Northeast Frontier Railway", 26.6830, 88.4430, 1.3, "ATVM", "WB"),
    ("SGUJ", "Siliguri Junction", "Northeast Frontier Railway", 26.7100, 88.4300, 0.9, "ATVM", "WB"),
    # Kolkata Metro (smart-card / token TVMs)
    ("MT-DKSW", "Dakshineswar Metro", "Kolkata Metro Blue Line", 22.6550, 88.3630, 0.8, "TVM", "WB"),
    ("MT-DDM", "Dum Dum Metro", "Kolkata Metro Blue Line", 22.6213, 88.4171, 1.6, "TVM", "WB"),
    ("MT-SBZ", "Shyambazar Metro", "Kolkata Metro Blue Line", 22.6010, 88.3730, 1.0, "TVM", "WB"),
    ("MT-GPK", "Girish Park Metro", "Kolkata Metro Blue Line", 22.5870, 88.3633, 0.9, "TVM", "WB"),
    ("MT-ESP", "Esplanade Metro", "Kolkata Metro Blue Line", 22.5646, 88.3510, 1.8, "TVM", "WB"),
    ("MT-PST", "Park Street Metro", "Kolkata Metro Blue Line", 22.5530, 88.3520, 1.3, "TVM", "WB"),
    ("MT-KLG", "Kalighat Metro", "Kolkata Metro Blue Line", 22.5190, 88.3450, 1.1, "TVM", "WB"),
    ("MT-KVS", "Kavi Subhash Metro", "Kolkata Metro Blue Line", 22.4720, 88.3950, 0.8, "TVM", "WB"),
    ("MT-HWM", "Howrah Maidan Metro", "Kolkata Metro Green Line", 22.5833, 88.3260, 1.0, "TVM", "WB"),
    ("MT-SEC5", "Sector V Metro", "Kolkata Metro Green Line", 22.5800, 88.4310, 1.4, "TVM", "WB"),

    # ================= AP =================
    ("BZA", "Vijayawada Junction", "South Central Railway", 16.5180, 80.6190, 1.6, "ATVM", "AP"),
    ("VSKP", "Visakhapatnam", "East Coast Railway", 17.7215, 83.2900, 1.4, "ATVM", "AP"),
    ("TPTY", "Tirupati", "South Central Railway", 13.6280, 79.4180, 1.4, "ATVM", "AP"),
    ("GNT", "Guntur Junction", "South Central Railway", 16.2990, 80.4570, 1.0, "ATVM", "AP"),

    # ================= AR =================
    ("NHLG", "Naharlagun", "Northeast Frontier Railway", 27.1040, 93.6950, 0.6, "ATVM", "AR"),

    # ================= AS =================
    ("GHY", "Guwahati", "Northeast Frontier Railway", 26.1820, 91.7510, 1.6, "ATVM", "AS"),
    ("DBRG", "Dibrugarh", "Northeast Frontier Railway", 27.4720, 94.9110, 0.9, "ATVM", "AS"),
    ("LMG", "Lumding Junction", "Northeast Frontier Railway", 25.7500, 93.1730, 0.7, "ATVM", "AS"),
    ("SCL", "Silchar", "Northeast Frontier Railway", 24.8170, 92.7830, 0.8, "ATVM", "AS"),

    # ================= BR =================
    ("PNBE", "Patna Junction", "East Central Railway", 25.6030, 85.1370, 1.9, "ATVM", "BR"),
    ("GAYA", "Gaya Junction", "East Central Railway", 24.8020, 84.9990, 1.2, "ATVM", "BR"),
    ("MFP", "Muzaffarpur Junction", "East Central Railway", 26.1200, 85.3840, 1.2, "ATVM", "BR"),
    ("BGP", "Bhagalpur", "Eastern Railway", 25.2460, 86.9800, 1.0, "ATVM", "BR"),

    # ================= CT =================
    ("R", "Raipur Junction", "South East Central Railway", 21.2580, 81.6300, 1.4, "ATVM", "CT"),
    ("BSP", "Bilaspur Junction", "South East Central Railway", 22.0750, 82.1550, 1.1, "ATVM", "CT"),
    ("DURG", "Durg Junction", "South East Central Railway", 21.1910, 81.2860, 0.9, "ATVM", "CT"),

    # ================= GA =================
    ("MAO", "Madgaon", "Konkan Railway", 15.2730, 73.9780, 1.1, "ATVM", "GA"),
    ("VSG", "Vasco da Gama", "South Western Railway", 15.3980, 73.8130, 0.7, "ATVM", "GA"),
    ("THVM", "Thivim", "Konkan Railway", 15.6220, 73.8650, 0.7, "ATVM", "GA"),

    # ================= GJ =================
    ("ADI", "Ahmedabad Junction", "Western Railway", 23.0260, 72.6010, 1.9, "ATVM", "GJ"),
    ("ST", "Surat", "Western Railway", 21.2050, 72.8410, 1.6, "ATVM", "GJ"),
    ("BRC", "Vadodara Junction", "Western Railway", 22.3100, 73.1810, 1.4, "ATVM", "GJ"),
    ("RJT", "Rajkot Junction", "Western Railway", 22.2910, 70.7930, 1.1, "ATVM", "GJ"),

    # ================= HR =================
    ("UMB", "Ambala Cantt", "Northern Railway", 30.3380, 76.8270, 1.3, "ATVM", "HR"),
    ("PNP", "Panipat Junction", "Northern Railway", 29.3900, 76.9750, 0.9, "ATVM", "HR"),
    ("ROK", "Rohtak Junction", "Northern Railway", 28.8950, 76.5910, 0.9, "ATVM", "HR"),
    ("GGN", "Gurugram", "Northern Railway", 28.4870, 77.0070, 1.2, "ATVM", "HR"),

    # ================= HP =================
    ("SML", "Shimla", "Northern Railway", 31.1040, 77.1650, 0.6, "ATVM", "HP"),
    ("UNA", "Una Himachal", "Northern Railway", 31.4650, 76.2700, 0.6, "ATVM", "HP"),

    # ================= JH =================
    ("RNC", "Ranchi", "South Eastern Railway", 23.3480, 85.3350, 1.3, "ATVM", "JH"),
    ("TATA", "Tatanagar Junction", "South Eastern Railway", 22.7700, 86.2000, 1.3, "ATVM", "JH"),
    ("DHN", "Dhanbad Junction", "East Central Railway", 23.7920, 86.4290, 1.3, "ATVM", "JH"),
    ("BKSC", "Bokaro Steel City", "South Eastern Railway", 23.6650, 86.1500, 0.8, "ATVM", "JH"),

    # ================= KA =================
    ("SBC", "KSR Bengaluru", "South Western Railway", 12.9780, 77.5700, 2.0, "ATVM", "KA"),
    ("YPR", "Yesvantpur Junction", "South Western Railway", 13.0230, 77.5500, 1.4, "ATVM", "KA"),
    ("MYS", "Mysuru Junction", "South Western Railway", 12.3160, 76.6450, 1.1, "ATVM", "KA"),
    ("UBL", "Hubballi Junction", "South Western Railway", 15.3500, 75.1500, 1.0, "ATVM", "KA"),
    ("MAQ", "Mangaluru Central", "Southern Railway", 12.8640, 74.8380, 0.9, "ATVM", "KA"),
    ("NM-MJS", "Majestic Metro", "Namma Metro", 12.9757, 77.5728, 1.8, "TVM", "KA"),
    ("NM-MGR", "MG Road Metro", "Namma Metro", 12.9755, 77.6067, 1.3, "TVM", "KA"),
    ("NM-IND", "Indiranagar Metro", "Namma Metro", 12.9784, 77.6408, 1.2, "TVM", "KA"),

    # ================= KL =================
    ("TVC", "Thiruvananthapuram Central", "Southern Railway", 8.4870, 76.9520, 1.4, "ATVM", "KL"),
    ("ERS", "Ernakulam Junction", "Southern Railway", 9.9690, 76.2900, 1.4, "ATVM", "KL"),
    ("CLT", "Kozhikode", "Southern Railway", 11.2470, 75.7800, 1.1, "ATVM", "KL"),
    ("TCR", "Thrissur", "Southern Railway", 10.5150, 76.2100, 1.0, "ATVM", "KL"),
    ("KM-ALV", "Aluva Metro", "Kochi Metro", 10.1100, 76.3530, 0.9, "TVM", "KL"),
    ("KM-EDP", "Edappally Metro", "Kochi Metro", 10.0250, 76.3080, 1.0, "TVM", "KL"),
    ("KM-MGR", "MG Road Metro (Kochi)", "Kochi Metro", 9.9830, 76.2820, 1.0, "TVM", "KL"),

    # ================= MP =================
    ("BPL", "Bhopal Junction", "West Central Railway", 23.2660, 77.4130, 1.5, "ATVM", "MP"),
    ("INDB", "Indore Junction", "Western Railway", 22.7170, 75.8680, 1.4, "ATVM", "MP"),
    ("JBP", "Jabalpur", "West Central Railway", 23.1660, 79.9510, 1.2, "ATVM", "MP"),
    ("GWL", "Gwalior", "North Central Railway", 26.2170, 78.1820, 1.1, "ATVM", "MP"),
    ("ET", "Itarsi Junction", "West Central Railway", 22.6150, 77.7630, 0.9, "ATVM", "MP"),

    # ================= MN =================
    ("JRBM", "Jiribam", "Northeast Frontier Railway", 24.8050, 93.1100, 0.5, "ATVM", "MN"),

    # ================= ML =================
    ("MNDP", "Mendipathar", "Northeast Frontier Railway", 25.9230, 90.6280, 0.5, "ATVM", "ML"),

    # ================= MZ =================
    ("BHRB", "Bairabi", "Northeast Frontier Railway", 24.1880, 92.5350, 0.5, "ATVM", "MZ"),

    # ================= NL =================
    ("DMV", "Dimapur", "Northeast Frontier Railway", 25.9070, 93.7270, 0.8, "ATVM", "NL"),

    # ================= OD =================
    ("BBS", "Bhubaneswar", "East Coast Railway", 20.2660, 85.8430, 1.5, "ATVM", "OD"),
    ("CTC", "Cuttack", "East Coast Railway", 20.4640, 85.8970, 1.1, "ATVM", "OD"),
    ("PURI", "Puri", "East Coast Railway", 19.8130, 85.8320, 1.0, "ATVM", "OD"),
    ("ROU", "Rourkela Junction", "South Eastern Railway", 22.2270, 84.8640, 1.0, "ATVM", "OD"),
    ("SBP", "Sambalpur", "East Coast Railway", 21.4600, 83.9600, 0.8, "ATVM", "OD"),

    # ================= PB =================
    ("ASR", "Amritsar Junction", "Northern Railway", 31.6330, 74.8670, 1.4, "ATVM", "PB"),
    ("LDH", "Ludhiana Junction", "Northern Railway", 30.9120, 75.8480, 1.5, "ATVM", "PB"),
    ("JUC", "Jalandhar City", "Northern Railway", 31.3330, 75.5880, 1.1, "ATVM", "PB"),
    ("BTI", "Bathinda Junction", "Northern Railway", 30.2120, 74.9450, 0.9, "ATVM", "PB"),

    # ================= RJ =================
    ("JP", "Jaipur Junction", "North Western Railway", 26.9200, 75.7870, 1.7, "ATVM", "RJ"),
    ("JU", "Jodhpur Junction", "North Western Railway", 26.2840, 73.0220, 1.2, "ATVM", "RJ"),
    ("AII", "Ajmer Junction", "North Western Railway", 26.4560, 74.6290, 1.1, "ATVM", "RJ"),
    ("KOTA", "Kota Junction", "West Central Railway", 25.2120, 75.8640, 1.1, "ATVM", "RJ"),
    ("UDZ", "Udaipur City", "North Western Railway", 24.5690, 73.7050, 0.9, "ATVM", "RJ"),

    # ================= TN =================
    ("MAS", "Chennai Central", "Southern Railway", 13.0830, 80.2750, 2.0, "ATVM", "TN"),
    ("MS", "Chennai Egmore", "Southern Railway", 13.0780, 80.2610, 1.6, "ATVM", "TN"),
    ("CBE", "Coimbatore Junction", "Southern Railway", 10.9960, 76.9670, 1.3, "ATVM", "TN"),
    ("MDU", "Madurai Junction", "Southern Railway", 9.9190, 78.1110, 1.3, "ATVM", "TN"),
    ("TPJ", "Tiruchchirappalli Junction", "Southern Railway", 10.7950, 78.6850, 1.0, "ATVM", "TN"),
    ("CM-CEN", "Chennai Central Metro", "Chennai Metro", 13.0820, 80.2730, 1.5, "TVM", "TN"),
    ("CM-ALD", "Alandur Metro", "Chennai Metro", 13.0040, 80.2010, 1.1, "TVM", "TN"),
    ("CM-AIR", "Chennai Airport Metro", "Chennai Metro", 12.9810, 80.1640, 1.0, "TVM", "TN"),

    # ================= TG =================
    ("SC", "Secunderabad Junction", "South Central Railway", 17.4340, 78.5010, 1.9, "ATVM", "TG"),
    ("HYB", "Hyderabad Deccan (Nampally)", "South Central Railway", 17.3920, 78.4680, 1.4, "ATVM", "TG"),
    ("KCG", "Kacheguda", "South Central Railway", 17.3880, 78.4980, 1.1, "ATVM", "TG"),
    ("WL", "Warangal", "South Central Railway", 17.9710, 79.6020, 0.9, "ATVM", "TG"),
    ("HM-AMP", "Ameerpet Metro", "Hyderabad Metro", 17.4370, 78.4480, 1.6, "TVM", "TG"),
    ("HM-MGB", "MG Bus Station Metro", "Hyderabad Metro", 17.3780, 78.4860, 1.2, "TVM", "TG"),
    ("HM-HTC", "HITEC City Metro", "Hyderabad Metro", 17.4480, 78.3810, 1.3, "TVM", "TG"),

    # ================= TR =================
    ("AGTL", "Agartala", "Northeast Frontier Railway", 23.7910, 91.2870, 0.7, "ATVM", "TR"),

    # ================= UP =================
    ("LKO", "Lucknow Charbagh", "Northern Railway", 26.8320, 80.9230, 1.8, "ATVM", "UP"),
    ("CNB", "Kanpur Central", "North Central Railway", 26.4540, 80.3510, 1.7, "ATVM", "UP"),
    ("PRYJ", "Prayagraj Junction", "North Central Railway", 25.4460, 81.8280, 1.5, "ATVM", "UP"),
    ("BSB", "Varanasi Junction", "Northern Railway", 25.3270, 82.9870, 1.5, "ATVM", "UP"),
    ("AGC", "Agra Cantt", "North Central Railway", 27.1580, 77.9890, 1.3, "ATVM", "UP"),
    ("GKP", "Gorakhpur Junction", "North Eastern Railway", 26.7590, 83.3820, 1.3, "ATVM", "UP"),
    ("GZB", "Ghaziabad", "Northern Railway", 28.6460, 77.4290, 1.3, "ATVM", "UP"),
    ("LM-CHB", "Charbagh Metro", "Lucknow Metro", 26.8330, 80.9200, 1.0, "TVM", "UP"),
    ("LM-HZG", "Hazratganj Metro", "Lucknow Metro", 26.8500, 80.9450, 0.9, "TVM", "UP"),
    ("DM-NCC", "Noida City Centre Metro", "Delhi Metro Blue Line", 28.5747, 77.3560, 1.2, "TVM", "UP"),

    # ================= UK =================
    ("DDN", "Dehradun", "Northern Railway", 30.3150, 78.0330, 1.0, "ATVM", "UK"),
    ("HW", "Haridwar Junction", "Northern Railway", 29.9480, 78.1610, 1.1, "ATVM", "UK"),
    ("KGM", "Kathgodam", "North Eastern Railway", 29.2620, 79.5400, 0.7, "ATVM", "UK"),

    # ================= CH =================
    ("CDG", "Chandigarh", "Northern Railway", 30.7050, 76.8210, 1.1, "ATVM", "CH"),

    # ================= DL =================
    ("NDLS", "New Delhi", "Northern Railway", 28.6430, 77.2190, 2.0, "ATVM", "DL"),
    ("DLI", "Old Delhi Junction", "Northern Railway", 28.6610, 77.2280, 1.7, "ATVM", "DL"),
    ("NZM", "Hazrat Nizamuddin", "Northern Railway", 28.5880, 77.2540, 1.6, "ATVM", "DL"),
    ("ANVT", "Anand Vihar Terminal", "Northern Railway", 28.6500, 77.3160, 1.5, "ATVM", "DL"),
    ("DM-RJC", "Rajiv Chowk Metro", "Delhi Metro", 28.6330, 77.2190, 2.0, "TVM", "DL"),
    ("DM-KSG", "Kashmere Gate Metro", "Delhi Metro", 28.6670, 77.2280, 1.6, "TVM", "DL"),
    ("DM-HKS", "Hauz Khas Metro", "Delhi Metro", 28.5430, 77.2060, 1.3, "TVM", "DL"),
    ("DM-DW21", "Dwarka Sector 21 Metro", "Delhi Metro", 28.5520, 77.0580, 1.1, "TVM", "DL"),

    # ================= JK =================
    ("JAT", "Jammu Tawi", "Northern Railway", 32.7050, 74.8820, 1.2, "ATVM", "JK"),
    ("SVDK", "Shri Mata Vaishno Devi Katra", "Northern Railway", 32.9840, 74.9300, 1.1, "ATVM", "JK"),
    ("SINA", "Srinagar", "Northern Railway", 34.0270, 74.7910, 0.8, "ATVM", "JK"),

    # ================= PY =================
    ("PDY", "Puducherry", "Southern Railway", 11.9270, 79.8300, 0.8, "ATVM", "PY"),
]
