/** Where Twiggy Genie has kitchens: the six cities of the dataset (docs/SPEC.md section 1). */
export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];

/**
 * The other cities of India by state, so that everybody finds their own. Capitals and places of
 * 100,000 people or more, and the largest ones of small states. Suburbs of the six are left out.
 * Names: GeoNames (geonames.org), CC BY 4.0, shortened and with today's spellings.
 */
export const OTHER_CITIES: Record<string, string[]> = {
  "Andaman and Nicobar Islands": [
    "Diglipur", "Mayabandar", "Port Blair", "Rangat",
  ],
  "Andhra Pradesh": [
    "Adoni", "Amaravati", "Anantapur", "Bhimavaram", "Chilakalurupet", "Chittoor", "Dharmavaram",
    "Eluru", "Gudivada", "Guntakal", "Guntur", "Hindupur", "Kadapa", "Kakinada", "Kurnool",
    "Machilipatnam", "Madanapalle", "Mangalagiri", "Nandyal", "Narasaraopet", "Nellore",
    "Ongole", "Proddatur", "Rajamahendravaram", "Srikakulam", "Tadepalligudem", "Tadpatri",
    "Thenali", "Tirupati", "Vijayawada", "Visakhapatnam", "Vizianagaram",
  ],
  "Arunachal Pradesh": [
    "Aalo", "Itanagar", "Naharlagun", "Pasighat", "Seppa", "Tezu",
  ],
  Assam: [
    "Biswanath Chariali", "Dibrugarh", "Guwahati", "Hojai", "Jorhat", "Morigaon", "Nagaon",
    "Silchar", "Tinsukia",
  ],
  Bihar: [
    "Arrah", "Aurangabad", "Bagaha", "Begusarai", "Bettiah", "Bhagalpur", "Bihar Sharif",
    "Buxar", "Chhapra", "Darbhanga", "Dehri", "Gaya", "Hajipur", "Jahanabad", "Jamalpur",
    "Katihar", "Kishanganj", "Motihari", "Munger", "Muzaffarpur", "Patna", "Purnia", "Saharsa",
    "Sasaram", "Siwan",
  ],
  Chandigarh: [
    "Chandigarh",
  ],
  Chhattisgarh: [
    "Ambikapur", "Balod", "Baloda Bazar", "Bemetara", "Bhilai", "Bilaspur", "Dhamtari", "Durg",
    "Jagdalpur", "Kawardha", "Kondagaon", "Korba", "Mungeli", "Raigarh", "Raipur", "Rajnandgaon",
    "Surajpur",
  ],
  "Dadra and Nagar Haveli and Daman and Diu": [
    "Daman", "Diu", "Silvassa",
  ],
  Goa: [
    "Calangute", "Curchorem", "Madgaon", "Mapusa", "Mormugao", "Panaji", "Ponda",
  ],
  Gujarat: [
    "Ahmedabad", "Amreli", "Anand", "Bharuch", "Bhavnagar", "Bhuj", "Bilimora", "Botad",
    "Chhota Udepur", "Dahod", "Deesa", "Gandhidham", "Gandhinagar", "Godhra", "Gondal",
    "Himatnagar", "Jamnagar", "Jetpur", "Junagadh", "Kalol", "Khambhaliya", "Lunavada",
    "Mehsana", "Modasa", "Morbi", "Nadiad", "Navsari", "Palanpur", "Patan", "Porbandar",
    "Rajkot", "Surat", "Surendranagar", "Vadodara", "Valsad", "Vapi", "Veraval",
  ],
  Haryana: [
    "Ambala", "Bahadurgarh", "Bhiwani", "Charkhi Dadri", "Faridabad", "Gurugram", "Hisar",
    "Jind", "Kaithal", "Karnal", "Kurukshetra", "Palwal", "Panchkula", "Panipat", "Rewari",
    "Rohtak", "Sirsa", "Sonipat", "Yamuna Nagar",
  ],
  "Himachal Pradesh": [
    "Baddi", "Dharamsala", "Mandi", "Nahan", "Shimla", "Solan", "Sundarnagar",
  ],
  "Jammu and Kashmir": [
    "Anantnag", "Bandipura", "Baramula", "Jammu", "Kathua", "Sopur", "Srinagar", "Udhampur",
  ],
  Jharkhand: [
    "Bokaro", "Deoghar", "Dhanbad", "Giridih", "Hazaribagh", "Jamshedpur", "Phusro", "Ranchi",
  ],
  Karnataka: [
    "Bagalkot", "Ballari", "Belagavi", "Bhadravati", "Bidar", "Chamrajnagar", "Chikkamagaluru",
    "Chitradurga", "Davangere", "Gadag", "Gangavati", "Hassan", "Hosapete", "Hubballi",
    "Kalaburagi", "Kolar", "Mandya", "Mangaluru", "Mysuru", "Raichur", "Ranebennur",
    "Shivamogga", "Tumakuru", "Udupi", "Vijayapura",
  ],
  Kerala: [
    "Alappuzha", "Kanhangad", "Kochi", "Kollam", "Kozhikode", "Malappuram", "Palakkad",
    "Ponnani", "Thiruvananthapuram", "Thrissur",
  ],
  Ladakh: [
    "Kargil", "Leh", "Padam",
  ],
  Lakshadweep: [
    "Kavaratti",
  ],
  "Madhya Pradesh": [
    "Agar", "Betul", "Bhind", "Bhopal", "Burhanpur", "Chhatarpur", "Chhindwara", "Damoh",
    "Datia", "Dewas", "Guna", "Gwalior", "Indore", "Itarsi", "Jabalpur", "Katni", "Khandwa",
    "Khargone", "Mandsaur", "Morena", "Nagda", "Narmadapuram", "Pithampur", "Ratlam", "Rewa",
    "Sagar", "Satna", "Sehore", "Seoni", "Shivpuri", "Singrauli", "Ujjain", "Vidisha",
  ],
  Maharashtra: [
    "Achalpur", "Ahilyanagar", "Akola", "Ambarnath", "Amravati", "Aurangabad", "Badlapur",
    "Barshi", "Beed", "Bhayandar", "Bhiwandi", "Bhusawal", "Chandrapur", "Dharashiv", "Dhule",
    "Dombivali", "Gondia", "Hinganghat", "Ichalkaranji", "Jalgaon", "Jalna", "Kalyan",
    "Kolhapur", "Latur", "Malegaon", "Nagpur", "Nanded", "Nandurbar", "Nashik", "Palghar",
    "Panvel", "Parbhani", "Pimpri-Chinchwad", "Sangli", "Satara", "Solapur", "Thane", "Udgir",
    "Ulhasnagar", "Virar", "Wardha", "Yavatmal",
  ],
  Manipur: [
    "Churachandpur", "Imphal", "Kakching", "Mayang Imphal", "Nambol", "Thoubal", "Ukhrul",
  ],
  Meghalaya: [
    "Jowai", "Nongstoin", "Nongthymmai", "Shella", "Shillong", "Tura",
  ],
  Mizoram: [
    "Aizawl", "Kolasib", "Lawngtlai", "Lunglei", "Saiha", "Serchhip",
  ],
  Nagaland: [
    "Chumukedima", "Dimapur", "Kohima", "Mokokchung", "Mon", "Tuensang", "Wokha", "Zunheboto",
  ],
  Odisha: [
    "Balasore", "Baripada", "Bhadrak", "Bhubaneswar", "Brahmapur", "Cuttack", "Jharsuguda",
    "Nabarangpur", "Puri", "Rourkela", "Sambalpur",
  ],
  Puducherry: [
    "Karaikal", "Puducherry", "Villianur",
  ],
  Punjab: [
    "Abohar", "Amritsar", "Barnala", "Batala", "Bathinda", "Fazilka", "Firozpur", "Hoshiarpur",
    "Jalandhar", "Khanna", "Ludhiana", "Malerkotla", "Moga", "Mohali", "Pathankot", "Patiala",
    "Phagwara", "Sri Muktsar Sahib",
  ],
  Rajasthan: [
    "Ajmer", "Alwar", "Banswara", "Baran", "Beawar", "Bharatpur", "Bhilwara", "Bhiwadi",
    "Bikaner", "Bundi", "Chittorgarh", "Churu", "Dhaulpur", "Gangapur", "Hanumangarh", "Hindaun",
    "Jaipur", "Jhunjhunu", "Jodhpur", "Kishangarh", "Kota", "Nagaur", "Pali", "Sawai Madhopur",
    "Sikar", "Sri Ganganagar", "Sujangarh", "Tonk", "Udaipur",
  ],
  Sikkim: [
    "Gangtok",
  ],
  "Tamil Nadu": [
    "Ambur", "Chengalpattu", "Coimbatore", "Cuddalore", "Dindigul", "Erode", "Hosur",
    "Kallakurichi", "Kanchipuram", "Karaikkudi", "Karur", "Kumarapalayam", "Kumbakonam",
    "Madurai", "Mayiladuthurai", "Nagapattinam", "Nagercoil", "Neyveli", "Ooty", "Pudukkottai",
    "Rajapalayam", "Ranipet", "Salem", "Sivakasi", "Thanjavur", "Thoothukudi", "Tiruchirappalli",
    "Tirunelveli", "Tirupattur", "Tiruppur", "Tiruvannamalai", "Vellore",
  ],
  Telangana: [
    "Adilabad", "Asifabad", "Bhongir", "Gadwal", "Jagtial", "Jangaon", "Kamareddy", "Karimnagar",
    "Khammam", "Kothagudem", "Mahbubabad", "Mahbubnagar", "Miryalaguda", "Nagarkurnool",
    "Nalgonda", "Narayanpet", "Nirmal", "Nizamabad", "Peddapalli", "Ramgundam", "Sangareddy",
    "Siddipet", "Sirsilla", "Suriapet", "Vikarabad", "Wanaparthy", "Warangal",
  ],
  Tripura: [
    "Agartala", "Belonia", "Bisalgarh", "Dharmanagar", "Kailashahar", "Khowai", "Teliamura",
    "Udaipur",
  ],
  "Uttar Pradesh": [
    "Agra", "Aligarh", "Amroha", "Ayodhya", "Azamgarh", "Bahraich", "Banda", "Bareilly", "Basti",
    "Budaun", "Bulandshahr", "Chanduasi", "Deoria", "Etah", "Etawah", "Farrukhabad", "Fatehpur",
    "Firozabad", "Gauriganj", "Ghaziabad", "Ghazipur", "Gonda", "Gorakhpur", "Greater Noida",
    "Gyanpur", "Hapur", "Hardoi", "Hathras", "Jaunpur", "Jhansi", "Kanpur", "Khurja",
    "Kushinagar", "Lakhimpur", "Lalitpur", "Loni", "Lucknow", "Mathura", "Mau", "Meerut",
    "Mirzapur", "Modinagar", "Moradabad", "Muzaffarnagar", "Noida", "Orai",
    "Pandit Deen Dayal Upadhyaya Nagar", "Pilibhit", "Prayagraj", "Raebareli", "Rampur",
    "Saharanpur", "Sambhal", "Shahjanpur", "Shamli", "Sitapur", "Sultanpur", "Unnao", "Varanasi",
  ],
  Uttarakhand: [
    "Dehradun", "Haldwani", "Haridwar", "Kashipur", "Ramnagar", "Rishikesh", "Roorkee",
    "Rudrapur",
  ],
  "West Bengal": [
    "Alipurduar", "Asansol", "Ashoknagar Kalyangarh", "Baharampur", "Baidyabati", "Bali",
    "Balurghat", "Bangaon", "Bankura", "Bansbaria", "Barasat", "Bardhaman", "Barrackpore",
    "Basirhat", "Bhadreswar", "Bhatpara", "Chandannagar", "Dam Dam", "Darjeeling", "Durgapur",
    "Habra", "Haldia", "Halisahar", "Hooghly", "Howrah", "Jaigaon", "Jalpaiguri", "Jamuria",
    "Jhargram", "Kamarhati", "Kanchrapara", "Kharagpur", "Khardah", "Kolkata", "Krishnanagar",
    "Kulti", "Madhyamgram", "Maheshtala", "Malda", "Midnapore", "Nabadwip", "Naihati",
    "Panihati", "Puruliya", "Raiganj", "Rajpur Sonarpur", "Raniganj", "Rishra", "Serampore",
    "Shantipur", "Shyamnagar", "Siliguri", "Titagarh", "Uluberiya",
  ],
};
