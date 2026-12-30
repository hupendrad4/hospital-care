"""Turns a text dump of the Kerala sample data into the fictional Hyderabad hospital (it was Nashik first; the database and scripts keep that name).
Every name here is invented. Change NAME to show the app under another invented name;
do not put a real hospital's name here without its written permission.
Usage: python3 local/nashik_convert.py < in.sql > out.sql
"""
import re, sys
NAME = "Arunatara Multispeciality Hospital"
PLACES = {
    "Community hospital in Kadavanthra, Ernakulam, with": "Fictional hospital for demonstration, set in Nashik, Maharashtra, with",
    "Specialty referral centre in Kakkanad, Ernakulam.": "Fictional referral hospital for demonstration, set in Nashik.",
    "Family medicine clinic in Mattancherry": "Fictional family clinic for demonstration",
    "18 Rain Tree Lane, Kadavanthra, Kochi, Ernakulam, Kerala": "18 Rain Tree Lane, Gangapur Road, Nashik, Maharashtra",
    "42 Cassia Crescent, Kakkanad, Kochi, Ernakulam, Kerala": "42 Cassia Crescent, Indira Nagar, Nashik, Maharashtra",
    "20 Harbour Garden Lane, Mattancherry, Kochi, Ernakulam, Kerala": "20 Garden Lane, Panchavati, Nashik, Maharashtra",
    "Kochi, Ernakulam, Kerala": "Nashik, Maharashtra",
    "OHC General Hospital": NAME, "Demo General Hospital": NAME,
    "OHC Specialty Hospital": "Arunatara Heart and Specialty Centre", "Demo Specialty Hospital": "Arunatara Heart and Specialty Centre",
    "OHC Family Clinic": "Arunatara Family Clinic", "Demo Family Clinic": "Arunatara Family Clinic",
    "Fort Kochi": "Old Nashik", "Kadavanthra": "Gangapur Road", "Kakkanad": "Indira Nagar", "Mattancherry": "Panchavati",
    "Kochi": "Nashik", "Cochin": "Nashik", "Ernakulam": "Nashik", "Kerala": "Maharashtra",
    "Periyar": "Godakath", "Malabar": "Deccan",
    "Kaloor": "College Road", "Edappally": "Satpur", "Palarivattom": "Cidco", "Vyttila": "Dwarka", "Thrippunithura": "Nashik Road",
    "Thevara": "Tidke Colony", "Aluva": "Deolali", "Kalamassery": "Ambad", "Maradu": "Makhmalabad",
    "Thekkedath House": "Shree Niwas", "Puthenpurayil": "Anand Sadan", "Kizhakkekara House": "Sai Krupa", "Sreenilayam": "Shree Sadan",
    "Kandathil House": "Matoshree Bungalow", "Shanthi Bhavan": "Shanti Bhavan", "Palathinkal": "Gurukrupa", "Chirayil House": "Tulsi Sadan",
    "Thomas Jacob": "Tushar Shirsath", "Church Lane": "Garden Lane",
}
# Family names usual in Maharashtra, in place of those usual in Kerala.
FAMILY = dict(zip(  # same number of names in both
    "Nair Menon Mathew Kurian Varma Joseph Panicker Kurup Pillai Rajan Varghese Thomas George Paul Koshy Babu Roy Raghavan Prasad Sabu Sivan Balan Narayan Jacob Soman Sadanandan Basheer Nambiar Cherian Philip Das Iyer Abraham Kumar".split(),
    "Patil Deshmukh Kulkarni Shinde Joshi Jadhav Pawar Bhosale More Chavan Gaikwad Wagh Sonawane Borse Ahire Kale Deshpande Gokhale Salunkhe Nikam Sawant Thakare Mahajan Bagul Kadam Shirsath Shaikh Phadke Lokhande Apte Dange Bhide Nerkar Khairnar".split()))
PINS = {"682020": "422013", "682030": "422009", "682002": "422003", "682017": "422005", "682024": "422007", "682025": "422009",
    "682019": "422011", "682301": "422101", "682013": "422002", "683101": "422401", "683104": "422010", "682304": "422003", "682001": "422001"}
# From the first, Nashik version to Hyderabad. The rules above lead to Nashik, so these come last.
HYDERABAD = {
    "Gangapur Road": "Banjara Hills", "Indira Nagar": "Madhapur", "Panchavati": "Himayatnagar", "College Road": "Ameerpet", "Satpur": "Kukatpally",
    "Cidco": "Hitec City", "Dwarka": "Secunderabad", "Nashik Road": "Uppal", "Tidke Colony": "Abids", "Deolali": "Gachibowli", "Ambad": "Miyapur",
    "Makhmalabad": "Narayanguda", "Old Nashik": "Charminar", "Nashik": "Hyderabad", "Maharashtra": "Telangana", "Godakath": "Golconda",
    "27AAAAA0000A1Z5": "36AAAAA0000A1Z5", "27BBBBB0000B1Z5": "36BBBBB0000B1Z5",
}
PINS_H = {"422013": "500034", "422009": "500081", "422003": "500029", "422005": "500016", "422007": "500072", "422011": "500003",
    "422101": "500039", "422002": "500001", "422401": "500032", "422010": "500049", "422001": "500002"}
# Some first names above are also family names ("Jacob Thomas"), so a few people would end up with two family names.
FIRST = {"Wagh": "Jayesh", "Jadhav": "Tushar", "Sonawane": "Girish"}
TWO = re.compile(r"(?<![A-Za-z0-9])(?<![A-Za-z] )(" + "|".join(FIRST) + r")( |\t)(?=(?:" + "|".join(sorted(set(FAMILY.values()) | {"Kuruvilla"})) + r")(?![A-Za-z]))")
def words(d): return re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, sorted(d, key=len, reverse=True))) + r")(?![A-Za-z0-9])"), d
assert len(FAMILY) == len(set(FAMILY.values()))
rules = [words(PLACES), words(FAMILY), words(PINS), words(HYDERABAD), words(PINS_H)]
for line in sys.stdin:
    for rx, d in rules: line = rx.sub(lambda m: d[m[1]], line)
    line = TWO.sub(lambda m: FIRST[m[1]] + m[2], line)
    sys.stdout.write(line)
