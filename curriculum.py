# Branch, semester, subject, and module data used by NoteVault.
# Changes here can affect academic filters, syllabus pages, and upload forms.

"""
RRCE 2025 Scheme (Academic Year 2026-27) Official Curriculum Seed Engine
Extracted directly from official Rajarajeshwari College of Engineering (RRCE)
Autonomous Scheme of Teaching and Examinations documents:
- Physics Cycle I Semester (2025 Scheme)
- Chemistry Cycle I Semester (2025 Scheme)
"""

from models import db, Branch, Subject, Module, SyllabusDetail

# CONTROLS: Stores the branches data value for this module.
BRANCHES_DATA = [
    {"code": "CSE", "name": "Computer Science & Engineering"},
    {"code": "AIML", "name": "Artificial Intelligence & Machine Learning"},
    {"code": "DS", "name": "Data Science"},
    {"code": "ISE", "name": "Information Science & Engineering"},
    {"code": "ECE", "name": "Electronics & Communication Engineering"},
    {"code": "EEE", "name": "Electrical & Electronics Engineering"},
    {"code": "ME", "name": "Mechanical Engineering (including R&A)"},
    {"code": "CE", "name": "Civil Engineering"},
]

# CONTROLS: Stores the request resource types value for this module.
REQUEST_RESOURCE_TYPES = (
    "Complete Module Notes",
    "Handwritten Notes",
    "Previous Year Question Papers (PYQs)",
    "IA Important Questions",
    "Lab Manual / Programs",
    "Textbooks / Reference PDF",
)

# CONTROLS: Stores the cie theory standard value for this module.
CIE_THEORY_STANDARD = (
    "Continuous Internal Evaluation (CIE) — 50 Marks:\n"
    "• Theory Internal Assessment (IA): 3 IA tests conducted for 50 marks each. "
    "The average of the best two assessments is scaled down to 40 marks.\n"
    "• Alternate Assessment Tool (AAT): Any two assessments as per college regulations for 10 marks.\n"
    "Total CIE = 50 Marks (Minimum passing marks: 20/50)."
)

# CONTROLS: Stores the cie integrated standard value for this module.
CIE_INTEGRATED_STANDARD = (
    "Continuous Internal Evaluation (CIE) — 50 Marks (Integrated Course):\n"
    "• Theory Component: 3 IA tests (50 marks each); average of best two scaled down to 25 marks.\n"
    "• Lab Component: Lab conduction & record evaluation (10 marks) + Lab internal test (15 marks) = 25 marks.\n"
    "Total CIE = 50 Marks (Minimum passing marks: 20/50)."
)

# CONTROLS: Stores the cie ncmc standard value for this module.
CIE_NCMC_STANDARD = (
    "Continuous Internal Evaluation (CIE) — 100 Marks (Non-Credit Mandatory Course):\n"
    "• Evaluated based on weekly activities, presentations, or objective tests for 100 marks.\n"
    "Grading: Pass / Not Pass (PP/NP) — Minimum passing marks: 40/100."
)

# CONTROLS: Stores the see standard value for this module.
SEE_STANDARD = (
    "Semester End Examination (SEE) — 50 Marks:\n"
    "• Duration: 3 Hours. Total paper marks = 100 Marks, scaled down to 50 Marks.\n"
    "• Part A: Compulsory Short Answer Questions (2 Marks / 1 Mark) covering complete syllabus for 20 Marks. No MCQs.\n"
    "• Part B: 10 questions (two questions of 16 marks from each module with internal choice). Students answer 5 full questions.\n"
    "Minimum passing marks: 18/50 in SEE, with a minimum aggregate (CIE + SEE) of 40/100."
)

# CONTROLS: Stores the see lab standard value for this module.
SEE_LAB_STANDARD = (
    "Semester End Examination (SEE) — 50 Marks (Practical / Graphics / Lab):\n"
    "• Evaluated jointly by one Internal Examiner and one External Examiner for 100 marks, scaled down to 50 marks.\n"
    "Minimum passing marks: 18/50."
)

# CONTROLS: Stores the see ncmc standard value for this module.
SEE_NCMC_STANDARD = (
    "Semester End Examination (SEE): None (Evaluated 100% through Continuous Internal Evaluation)."
)

# ==============================================================================
# OFFICIAL SEMESTER 1 COURSES BY BRANCH (RRCE 2025 SCHEME)
# ==============================================================================

# 1. CSE & ISE (Physics Group - Semester 1)
# CONTROLS: Stores the cse ise sem1 value for this module.
CSE_ISE_SEM1 = [
    {
        "code": "B25MCS101",
        "name": "Calculus and Linear Algebra",
        "cycle": "Physics",
        "credits": 4,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. B. S. Grewal, Higher Engineering Mathematics, Khanna Publishers, 44th Edition, 2021.\n"
            "2. Gilbert Strang, Linear Algebra and its Applications, Cengage Publications, 4th Edition, 2022.\n"
            "3. Seymour Lipschutz and Marc Lipson, Linear Algebra, Schaum’s outlines series, 4th Edition, 2008."
        ),
        "reference_books": (
            "1. V. Ramana, Higher Engineering Mathematics, McGraw-Hill Education, 11th Ed., 2017.\n"
            "2. James Stewart, Calculus, Cengage Publications, 7th Ed., 2019.\n"
            "3. David Poole, Linear Algebra: A Modern Introduction, Cengage Publishers, 4th Ed., 2014."
        ),
        "modules": [
            {
                "module_number": 1,
                "title": "Calculus & Multivariable Functions",
                "description": "Partial differentiation, total derivative, differentiation of composite functions, Jacobian, Statement of Taylor’s and Maclaurin’s series expansion for two variables. Maxima and minima for the function of two variables.",
            },
            {
                "module_number": 2,
                "title": "Vector Calculus & Curvilinear Coordinates",
                "description": "Scalar and vector fields, Gradient, directional derivatives, divergence and curl - physical interpretation, solenoidal and irrotational vector fields, scalar potential. Polar coordinates, curvilinear coordinates, cylindrical and spherical transformations.",
            },
            {
                "module_number": 3,
                "title": "System of Linear Equations, Eigenvalues & Eigenvectors",
                "description": "Elementary row transformation of a matrix, Echelon form, rank of a matrix. Consistency and solution of system of linear equations: Gauss elimination method. Applications: Traffic flow. Eigenvalues and Eigenvectors, modal matrix, diagonalization.",
            },
            {
                "module_number": 4,
                "title": "Vector Space",
                "description": "Vector spaces: definition and examples, subspace definition and examples. Linear Combinations, linear span, linearly independent and dependent sets, basis and dimension, row space and column space of a matrix, Coordinate vector, inner products and orthogonality.",
            },
            {
                "module_number": 5,
                "title": "Linear Transformation",
                "description": "Definition and examples, algebra of linear transformations, matrix of a linear transformation. Singular, non-singular linear transformations and invertible linear transformations. Rank and nullity of linear transformations, Rank-Nullity theorem.",
            },
        ],
    },
    {
        "code": "B25PCS102",
        "name": "Quantum Physics and Applications",
        "cycle": "Physics",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. Satyendra Sharma and Jyotsna Sharma, Engineering Physics, Pearson, 2018.\n"
            "2. S L Kakani, Shubra Kakani, Engineering Physics, 3rd Edition, CBS Publishers, 2020.\n"
            "3. S. O. Pillai, Solid State Physics, New Age International.\n"
            "4. Parag. K. Lala, Quantum Computing, McGraw Hill, 2020."
        ),
        "reference_books": (
            "1. Arthur Beiser, Concepts of Modern Physics, 6th Edition, McGraw-Hill.\n"
            "2. D. J. Griffiths, Introduction to Quantum Mechanics, Pearson.\n"
            "3. M. Tinkham, Introduction to Superconductivity, 2nd Edition, Dover Publications."
        ),
        "modules": [
            {
                "module_number": 1,
                "title": "Quantum Mechanics",
                "description": "de Broglie Hypothesis, Heisenberg’s Uncertainty Principle and application (Non-existence of electrons inside nucleus), Wave Function, Time independent Schrödinger wave equation (Derivation), Born Interpretation, 1D infinite potential well, quantum tunneling.",
            },
            {
                "module_number": 2,
                "title": "Electrical Properties of Metals and Semiconductors",
                "description": "Classical free electron theory, Quantum Free Electron Theory, Density of States, Fermi Dirac statistics, Fermi Energy, electrical conductivity in intrinsic semiconductor, Fermi level derivations, Hall effect, Numerical Problems.",
            },
            {
                "module_number": 3,
                "title": "Superconductivity",
                "description": "Zero resistance state, Meissner effect, Critical temperature, Critical field, Formation of Cooper pairs, BCS Theory, Type-I and Type-II superconductors, Formation of Vortices, Cooper pair Tunneling, Josephson junction, SQUID.",
            },
            {
                "module_number": 4,
                "title": "Photonics & Optical Fibers",
                "description": "Einstein’s A and B coefficients, Population inversion and metastable states, Semiconductor diode LASER, Photo diode working, Optical fiber, Numerical aperture derivation, V-number, attenuation mechanisms, fiber communication system.",
            },
            {
                "module_number": 5,
                "title": "Quantum Computing",
                "description": "Moore’s law limitations, Classical vs Quantum Computation, Qubit properties, Bloch Sphere, Dirac notation, Superconducting qubits, Harmonic oscillator, Quantum Gates (Pauli Gates, Phase gate, Hadamard Gate, CNOT gate).",
            },
        ],
    },
    {
        "code": "B25EGK103",
        "name": "Engineering Graphics",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_LAB_STANDARD,
        "textbooks": (
            "1. K. R. Gopalakrishna & Sudhir Gopalakrishna, A Textbook of Computer Aided Engineering Drawing, 39th Edition, Subash Stores, 2017.\n"
            "2. N.D. Bhatt, Engineering Drawing: Plane and Solid Geometry, 53rd Edition, Charotar Publishing House, 2023."
        ),
        "reference_books": (
            "1. S. N. Lal and T. Madhusudhan, Engineering Visualisation, Cengage Learning, 2022.\n"
            "2. P.J. Shah, Computer Aided Engineering Drawing, S. Chand Publishing, 2021."
        ),
        "modules": [
            {
                "module_number": 1,
                "title": "Introduction to CAD & Orthographic Projections",
                "description": "BIS Conventions, Scales, CAD software coordinate system, Orthographic projections of points in 1st and 3rd quadrants, projections of lines in 1st quadrant, projections of regular planes (triangular, square, rectangular, pentagonal, hexagonal, circular).",
            },
            {
                "module_number": 2,
                "title": "Orthographic Projection of Solids",
                "description": "Orthographic projection of right regular solids resting on HP and inclined to both principal planes: Prisms, Pyramids, Cylinders and Cones.",
            },
            {
                "module_number": 3,
                "title": "Section of Solids & Development of Lateral Surfaces",
                "description": "Section planes, apparent and true shapes of right regular solids. Development of lateral surfaces of Prisms, Pyramids, Cylinders, Cones, frustums, and applications like funnels and trays.",
            },
            {
                "module_number": 4,
                "title": "Isometric Views & Projections",
                "description": "Isometric projections, isometric scale, isometric views of cube, regular prisms, pyramids, cylinders, cones, spheres, combination of solids, and conversion of isometric drawings to orthographic views.",
            },
            {
                "module_number": 5,
                "title": "Computer Network Drawing & 3D Modeling",
                "description": "2D Network drawing with wired and wireless topologies. 3D Modeling of Raspberry Pi / Arduino boards, routers, switches, IoT devices and concept of converting to 3D printing format (stl).",
            },
        ],
    },
    {
        "code": "B25ESB104",
        "name": "Introduction to Electrical Engineering",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. D C Kulshreshtha, Basic Electrical Engineering, Tata McGraw Hill, 1st Edition, 2019."
        ),
        "reference_books": (
            "1. B.L. Theraja, A Textbook of Electrical Technology, S Chand, reprint 2014.\n"
            "2. D. P. Kothari and I. J. Nagrath, Basic Electrical Engineering, Tata McGraw Hill, 4th Ed., 2019.\n"
            "3. V. K. Mehta, Rohit Mehta, Principles of Electrical Engineering & Electronics, S. Chand, 2015."
        ),
        "modules": [
            {
                "module_number": 1,
                "title": "Power Generation & DC Circuits",
                "description": "Hydel, Nuclear, Solar and Wind power generation block diagrams. Ohm’s Law and limitations, KCL & KVL, Series, Parallel, and Series-Parallel circuits, Power and Energy numericals.",
            },
            {
                "module_number": 2,
                "title": "Single Phase & Three Phase Circuits",
                "description": "Voltage and current relationships with phasor diagrams in R, L, C, R-L, R-C, R-L-C circuits, power factor. Generation of three-phase AC, Star and Delta connections, relationship between line and phase values.",
            },
            {
                "module_number": 3,
                "title": "DC Machines & Transformers",
                "description": "DC Generator operation, EMF equation, types. DC Motor operation, Back EMF, torque equation, speed control. Single phase transformer principle, types, losses and efficiency.",
            },
            {
                "module_number": 4,
                "title": "Renewable Energy Applications & Electric Vehicles",
                "description": "Photovoltaic Systems, Solar distillation, Solar Pond electric power plant, Off-grid solar inverter, Urban waste to energy. Introduction to EV history, general block diagram, benefits.",
            },
            {
                "module_number": 5,
                "title": "Domestic Wiring, Safety & Electricity Bill",
                "description": "Types of wiring (casing, capping, 2-way and 3-way control). Fuse and Miniature Circuit Breakers (MCB), Earthing and precautions against electric shock. Electricity tariffs and domestic consumer bill calculation.",
            },
        ],
    },
    {
        "code": "B25PIC105",
        "name": "Programming in C",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. Reema Thareja, Computer Fundamentals and Programming in C, Oxford University Press, 2nd Ed., 2017."
        ),
        "reference_books": (
            "1. E. Balagurusamy, Programming in ANSI C, 7th Edition, Tata McGraw-Hill.\n"
            "2. Brian W. Kernighan and Dennis M. Ritchie, The C Programming Language, 2nd Edition, Prentice Hall.\n"
            "3. Yashavant Kanetkar, Let Us C, 13th Edition, BPB Publications."
        ),
        "modules": [
            {
                "module_number": 1,
                "title": "Fundamentals to Computer & Overview of C",
                "description": "Computer generations, characteristics, algorithms, flowcharts, pseudocode. Structure of C program, compilation, data types, variables, constants, I/O statements, expressions.",
            },
            {
                "module_number": 2,
                "title": "Operators & Decision Control Statements",
                "description": "Operators in C, type conversion, conditional branching (if, if-else, nested if, switch), iterative looping statements (while, do-while, for), nested loops, break, continue, goto.",
            },
            {
                "module_number": 3,
                "title": "Functions & Arrays",
                "description": "Function definition, declaration, call, parameter passing, storage classes, recursion. 1D and 2D arrays, matrix operations, searching (linear) and sorting (bubble sort) algorithms.",
            },
            {
                "module_number": 4,
                "title": "Strings & Pointers",
                "description": "String declaration, initialization, string I/O and library functions. Pointers introduction, pointer variables, types of pointers, passing arguments to functions using pointers.",
            },
            {
                "module_number": 5,
                "title": "Structures, Unions & File Management",
                "description": "Structures, nested structures, array of structures, unions, enumerated data types. File operations: open, close, read, write, append, simple data file processing.",
            },
        ],
    },
    {
        "code": "B25SSK106",
        "name": "Soft Skills",
        "cycle": "Physics",
        "credits": 0,
        "cie": CIE_NCMC_STANDARD,
        "see": SEE_NCMC_STANDARD,
        "textbooks": (
            "1. Oxford Advanced Learner’s Dictionary.\n"
            "2. Miles Craven, Cambridge English Skills: Real Listening and Speaking.\n"
            "3. Nitin Bhatnagar and Mamta Bhatnagar, Communicative English for Professionals."
        ),
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Communication, Persuasion & Active Listening",
                "description": "Principles of clear professional exchange of ideas, persuasion techniques (logical, emotional, ethical appeals), self-awareness (SWOC), active listening and paraphrasing.",
            },
            {
                "module_number": 2,
                "title": "Emotional Intelligence, Stress & Time Management",
                "description": "Recognizing and managing emotions, empathy, stress triggers and relaxation techniques, Eisenhower Matrix, SMART goals, adaptability and resilience.",
            },
            {
                "module_number": 3,
                "title": "Goal Setting, Empathy & Creativity",
                "description": "Defining personal aspirations, aligning with long-term vision, understanding empathy vs sympathy in workplace, creativity techniques (mind-mapping, SCAMPER).",
            },
            {
                "module_number": 4,
                "title": "Problem Solving & Professional Discipline",
                "description": "Root cause analysis, 5 Whys and Fishbone diagram, building accountability and consistent professional work habits.",
            },
            {
                "module_number": 5,
                "title": "Collaboration, Negotiation & Critical Thinking",
                "description": "Working in diverse teams, win-win negotiation strategies, synthesizing information to make well-reasoned decisions.",
            },
        ],
    },
    {
        "code": "B25IDL108",
        "name": "Innovation and Design Thinking Lab",
        "cycle": "Common",
        "credits": 1,
        "cie": (
            "Continuous Internal Evaluation (100 Marks — Project-Based):\n"
            "• 4 Review phases evaluated at 25 marks each:\n"
            "  Phase 1: Topic selection & problem formulation (25 M)\n"
            "  Phase 2: Ideation sprint & empathy research (25 M)\n"
            "  Phase 3: Rapid prototyping & poster design (25 M)\n"
            "  Phase 4: Project exhibition, video, demo & report (25 M)\n"
            "Total = 100 Marks (Passing min: 40/100)."
        ),
        "see": SEE_NCMC_STANDARD,
        "textbooks": "Atal Idea Lab / Makers Space Innovation Guidelines, RRCE.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Orientation & Team Formation",
                "description": "Social entrepreneurship, innovation vs invention, 5 stages of design thinking: Empathize, Define, Ideate, Prototype, Test. Interdisciplinary team building.",
            },
            {
                "module_number": 2,
                "title": "Empathy & Field Exploration",
                "description": "Field visits (public places, industry, village, NGOs), stakeholder interviews and recording observations in university activity logbooks.",
            },
            {
                "module_number": 3,
                "title": "Problem Definition & Ideation Sprint",
                "description": "Problem framing using 'How Might We' approach, affinity clustering, problem tree analysis, mind mapping and creative idea filtering.",
            },
            {
                "module_number": 4,
                "title": "Rapid Prototyping (Makers Space)",
                "description": "Building low-fidelity and working models using Arduino, 3D printers, digital fabrication, and user feedback iteration loops.",
            },
            {
                "module_number": 5,
                "title": "Final Demo, Social Pitch & Exhibition",
                "description": "Project pitching to jury, prototype presentation, social impact assessment, project video demonstration, report and exhibition.",
            },
        ],
    },
    {
        "code": "B25SKK109",
        "name": "Samskrutika Kannada (ಸಾಂಸ್ಕೃತಿಕ ಕನ್ನಡ)",
        "cycle": "Common",
        "credits": 1,
        "cie": CIE_THEORY_STANDARD,
        "see": "SEE (50 Marks): Multiple Choice Questions (MCQ) for 50 questions (1 mark each). Duration: 1 Hour.",
        "textbooks": "ಸಾಂಸ್ಕೃತಿಕ ಕನ್ನಡ, ಡಾ. ಹಿ. ಚಿ. ಬೋರಲಿಂಗಯ್ಯ ಮತ್ತು ಡಾ. ಎಲ್. ತಿಮ್ಮೇಶ, ಪ್ರಸಾರಾಂಗ, ವಿಟಿಯು ಬೆಳಗಾವಿ.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "ಕನ್ನಡ ಸಂಸ್ಕೃತಿ ಮತ್ತು ಭಾಷೆ ಕುರಿತಾದ ಲೇಖನಗಳು",
                "description": "ಕರ್ನಾಟಕ ಸಂಸ್ಕೃತಿ - ಹಂಪಾ ನಾಗರಾಜಯ್ಯ; ಕರ್ನಾಟಕ ಏಕೀಕರಣ - ಜಿ. ವೆಂಕಟಸುಬ್ಬಯ್ಯ; ಆಡಳಿತ ಭಾಷೆಯಾಗಿ ಕನ್ನಡ - ಡಾ. ಎಲ್. ತಿಮ್ಮೇಶ.",
            },
            {
                "module_number": 2,
                "title": "ಆಧುನಿಕ ಪೂರ್ವ ಕಾವ್ಯ ಭಾಗ",
                "description": "ವಚನಗಳು (ಬಸವಣ್ಣ, ಅಕ್ಕಮಹಾದೇವಿ, ಅಲ್ಲಮಪ್ರಭು); ಕೀರ್ತನೆಗಳು (ಪುರಂದರದಾಸರು, ಕನಕದಾಸರು); ತತ್ವಪದಗಳು (ಶಿಶುನಾಳ ಶರೀಫ).",
            },
            {
                "module_number": 3,
                "title": "ಆಧುನಿಕ ಕಾವ್ಯ ಭಾಗ",
                "description": "ಡಿವಿಜಿ ರವರ ಮಂಕುತಿಮ್ಮನ ಕಗ್ಗದಿಂದ ಆಯ್ದ ಭಾಗಗಳು; ಕುರುಡು ಕಾಂಚಾಣ - ದ. ರಾ. ಬೇಂದ್ರೆ; ಹೊಸಬಾಳಿನ ಗೀತೆ - ಕುವೆಂಪು.",
            },
            {
                "module_number": 4,
                "title": "ತಾಂತ್ರಿಕ ವ್ಯಕ್ತಿಗಳ ಪರಿಚಯ",
                "description": "ಡಾ. ಸರ್. ಎಂ. ವಿಶ್ವೇಶ್ವರಯ್ಯ : ವ್ಯಕ್ತಿ ಮತ್ತು ಐತಿಹ್ಯ - ಎ. ಎನ್. ಮೂರ್ತಿರಾವ್; ಕರಕುಶಲ ಕಲೆಗಳು ಮತ್ತು ಪರಂಪರೆಯ ವಿಜ್ಞಾನ - ಕರೀಗೌಡ ಬೀಚನಹಳ್ಳಿ.",
            },
            {
                "module_number": 5,
                "title": "ಸಾಂಸ್ಕೃತಿಕ ಜಾನಪದ ಮತ್ತು ಪ್ರವಾಸ ಕಥನ",
                "description": "ಯುಗಾದಿ - ವಸುಧೇಂದ್ರ; ಮ್ಯಾಗಾನೆ ಎಂಬ ಗಿರಿಜನ ಪರ್ವತ - ಹಿ. ಚಿ. ಬೋರಲಿಂಗಯ್ಯ.",
            },
        ],
    },
    {
        "code": "B25BKK109",
        "name": "Balake Kannada (ಬಳಕೆ ಕನ್ನಡ - Kannada for Usage)",
        "cycle": "Common",
        "credits": 1,
        "cie": CIE_THEORY_STANDARD,
        "see": "SEE (50 Marks): Multiple Choice Questions (MCQ) for 50 questions (1 mark each). Duration: 1 Hour.",
        "textbooks": "ಬಳಕೆ ಕನ್ನಡ, ಡಾ. ಎಲ್. ತಿಮ್ಮೇಶ, ಪ್ರಸಾರಾಂಗ, ವಿಟಿಯು ಬೆಳಗಾವಿ.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Basics & Personal Pronouns",
                "description": "Necessity of learning a local language, tips for polite conversation, Personal Pronouns, Possessive Forms, Interrogative words.",
            },
            {
                "module_number": 2,
                "title": "Nouns, Adjectives & Locative Cases",
                "description": "Possessive forms of nouns, dubitive questions, Qualitative, Quantitative and Color Adjectives, Numerals, Predictive forms and Locative case.",
            },
            {
                "module_number": 3,
                "title": "Dative Cases & Ordinal Numerals",
                "description": "Dative Cases and Numerals, Ordinal numerals, Plural markers, Defective/Negative verbs and Color adjectives.",
            },
            {
                "module_number": 4,
                "title": "Imperative Words & Accusative Cases",
                "description": "Permission, commands, encouraging and urging words (imperative sentences), Accusative cases and potential forms in general conversation.",
            },
            {
                "module_number": 5,
                "title": "Tenses & Sentence Formations",
                "description": "Different types of Tense, Time and Verbs, Formation of Past, Future and Present Tense sentences with verb forms.",
            },
        ],
    },
]

# 2. EEE (Physics Group - Semester 1)
# CONTROLS: Stores the eee sem1 value for this module.
EEE_SEM1 = [
    {
        "code": "B25MEE101",
        "name": "Differential Calculus and Linear Algebra",
        "cycle": "Physics",
        "credits": 4,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. B.S. Grewal, Higher Engineering Mathematics, Khanna Publishers, 44th Edition, 2021.\n"
            "2. E. Kreyszig, Advanced Engineering Mathematics, John Wiley & Sons, 10th Edition, 2018.\n"
            "3. Gilbert Strang, Linear Algebra and its Applications, Cengage Publications, 4th Edition, 2022."
        ),
        "reference_books": "1. B.V. Ramana, Higher Engineering Mathematics, McGraw-Hill, 11th Edition, 2017.",
        "modules": [
            {
                "module_number": 1,
                "title": "Differential Calculus & Polar Curves",
                "description": "Polar curves, angle between radius vector and tangent, angle between polar curves, pedal equations, curvature and radius of curvature in Cartesian, polar, parametric and pedal forms.",
            },
            {
                "module_number": 2,
                "title": "Power Series & Multivariable Calculus",
                "description": "Taylor’s and Maclaurin’s series for one variable, L’Hospital’s rule, partial differentiation, total derivative, composite functions, Jacobian, Maxima and minima for two variables.",
            },
            {
                "module_number": 3,
                "title": "First Order & Non-Linear ODE",
                "description": "Exact and reducible to exact differential equations, integrating factors, Linear and Bernoulli’s equations, orthogonal trajectories, L-R and C-R circuits, Clairaut’s equations.",
            },
            {
                "module_number": 4,
                "title": "Higher Order Linear ODEs",
                "description": "Higher order linear ODEs with constant coefficients, method of variation of parameters, Cauchy’s and Legendre’s homogeneous differential equations, L-C-R circuits.",
            },
            {
                "module_number": 5,
                "title": "Linear Algebra & Eigenvalues",
                "description": "Elementary transformations, Echelon form, rank of a matrix, consistency of linear equations, Gauss elimination and Gauss-Seidel methods, Eigenvalues, Rayleigh power method.",
            },
        ],
    },
    {
        "code": "B25PEE102",
        "name": "Electrical Engineering Materials",
        "cycle": "Physics",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. S. O. Pillai, Solid State Physics, 8th Edition, New Age International, 2018.\n"
            "2. Satyendra Sharma and Jyotsna Sharma, Engineering Physics, Pearson, 2018.\n"
            "3. M.N. Avadhanulu & P.G. Kshirsagar, A Textbook of Engineering Physics, S. Chand, 2014."
        ),
        "reference_books": "1. R. K. Shukla, Electrical Engineering Materials, Tata McGraw-Hill, 2017.",
        "modules": [
            {
                "module_number": 1,
                "title": "Dielectric and Magnetic Materials",
                "description": "Electrical polarization mechanisms, Clausius-Mossotti relation, frequency dependence of dielectric constant, SF6 gas, ferromagnetic hysteresis, hard and soft magnetic materials, transformer cores.",
            },
            {
                "module_number": 2,
                "title": "Thermoelectric Materials and Devices",
                "description": "Seebeck and Peltier effects, Thomson effect, Thermoelectric generators (TEG) and coolers (TEC), applications in automobile exhausts, space program radioisotope generators.",
            },
            {
                "module_number": 3,
                "title": "Electrical Properties of Metals and Semiconductors",
                "description": "Classical and Quantum free electron theory, Fermi Dirac statistics, Fermi Energy, electrical conductivity in semiconductors, Hall effect and applications.",
            },
            {
                "module_number": 4,
                "title": "Superconductivity",
                "description": "Zero resistance state, Meissner effect, Cooper pairs, BCS Theory, Type-I & Type-II superconductors, Josephson junction, SQUID, MAGLEV applications.",
            },
            {
                "module_number": 5,
                "title": "Photonics & Optical Fiber Communications",
                "description": "Einstein coefficients, LASER diodes, Photodiode, Avalanche Diode, optical fiber numerical aperture, V-number, attenuation mechanisms, point-to-point communication.",
            },
        ],
    },
    {
        "code": "B25EGK103",
        "name": "Engineering Graphics",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_LAB_STANDARD,
        "textbooks": "1. K. R. Gopalakrishna, Computer Aided Engineering Drawing, Subash Stores, 2017.",
        "reference_books": "",
        "modules": CSE_ISE_SEM1[2]["modules"],
    },
    {
        "code": "B25ESE104",
        "name": "Essentials of Information Technology",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. J. Glenn Brookshear and Dennis Brylow, Computer Science: An Overview, 12th Edition, Pearson, 2017."
        ),
        "reference_books": "1. V. Rajaraman, Introduction to Information Technology, 3rd Edition, PHI Learning, 2018.",
        "modules": [
            {
                "module_number": 1,
                "title": "Data Storage & Data Manipulation",
                "description": "Bits storage, Main memory, Mass storage, Binary representation of integers and fractions, Computer architecture, machine language, program execution.",
            },
            {
                "module_number": 2,
                "title": "Operating Systems & Algorithms",
                "description": "Operating system architecture, process coordination, security, algorithm concepts, algorithm representation and discovery.",
            },
            {
                "module_number": 3,
                "title": "Networking, Internet & Cybersecurity",
                "description": "Network fundamentals, Internet protocols, WWW, Cybersecurity overview, Information security model, cyber hygiene, ethical issues in IT.",
            },
            {
                "module_number": 4,
                "title": "Software Engineering & Database Systems",
                "description": "Software life cycle, engineering methodologies, modularity, database fundamentals, Relational Model, queries.",
            },
            {
                "module_number": 5,
                "title": "HTML, Web Development & Computer Graphics",
                "description": "HTML, CSS basics, website structure and storyboarding, Computer graphics scope, 3D graphics modeling and rendering.",
            },
        ],
    },
    {
        "code": "B25EEE105",
        "name": "Basics of Electrical Engineering",
        "cycle": "Physics",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. D C Kulshreshtha, Basic Electrical Engineering, Tata McGraw Hill, 2019.",
        "reference_books": "1. B.L. Theraja, Electrical Technology, S Chand, 2014.",
        "modules": [
            {
                "module_number": 1,
                "title": "DC Circuits, Electrostatics & Electromagnetism",
                "description": "Ohm’s law, Kirchhoff’s laws, series-parallel circuits, Reciprocity theorem, Coulombs law, Faraday’s law of induction, self and mutual inductance, coefficient of coupling.",
            },
            {
                "module_number": 2,
                "title": "Single-Phase AC Circuits",
                "description": "Generation of sinusoidal voltage, RMS, average, form factor, phasor diagrams of R, L, C, R-L, R-C, R-L-C circuits, real, reactive, and apparent power, power factor.",
            },
            {
                "module_number": 3,
                "title": "Three-Phase AC Circuits",
                "description": "Generation of 3-phase power, phase sequence, balanced star and delta connections, line and phase values, 3-phase power measurement by two-wattmeter method.",
            },
            {
                "module_number": 4,
                "title": "Transformers & DC Motors",
                "description": "Single phase transformer construction, EMF equation, losses, efficiency, DC Motor principle, back EMF, characteristics, speed control, torque equation.",
            },
            {
                "module_number": 5,
                "title": "Measuring Instruments, Wiring & Safety",
                "description": "PMMC and PMMI instruments, casing-capping wiring, two-way/three-way load control, MCB, RCCB, earthing, two-part electricity tariff calculation.",
            },
        ],
    },
    CSE_ISE_SEM1[5],  # Soft Skills
    CSE_ISE_SEM1[6],  # IDT Lab
    CSE_ISE_SEM1[7],  # Kannada
]

# 3. AIML & CSD (Chemistry Group - Semester 1)
# CONTROLS: Stores the aiml sem1 value for this module.
AIML_SEM1 = [
    CSE_ISE_SEM1[0],  # B25MCS101 Calculus & Linear Algebra
    {
        "code": "B25CCS102",
        "name": "Chemistry for Smart Systems",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. P.C. Jain and Monika Jain, Engineering Chemistry, Dhanpat Rai Publishing.",
        "reference_books": "1. R.V. Gadag and A. Nityananda Shetty, Engineering Chemistry, I.K. International.",
        "modules": [
            {
                "module_number": 1,
                "title": "Electrochemistry & Chemical Sensors",
                "description": "Electrode potential, concentration cells, Calomel electrode, Glass pH electrode, electrochemical sensors, conductometric sensors, applications in smart monitoring.",
            },
            {
                "module_number": 2,
                "title": "Batteries & Next-Generation Energy Systems",
                "description": "Classification of batteries, Li-Ion battery construction, working and applications, sodium-ion batteries, supercapacitors in portable electronics.",
            },
            {
                "module_number": 3,
                "title": "Polymers & Smart Materials",
                "description": "Molecular weight of polymers (number and weight average), conducting polymers (polyacetylene, polyaniline), synthesis, properties and applications.",
            },
            {
                "module_number": 4,
                "title": "Memory Devices & Organic Semiconductors",
                "description": "Organic semiconductors used in memory devices, p-type pentacene and n-type perfluoropentacene, molecular switches and electronic memory storage.",
            },
            {
                "module_number": 5,
                "title": "Nanomaterials & Environmental Green Chemistry",
                "description": "Carbon nanotubes (CNTs), graphene synthesis, water purification by reverse osmosis, twelve principles of green chemistry in computing infrastructure.",
            },
        ],
    },
    {
        "code": "B25AAK103",
        "name": "Introduction to AI and Applications",
        "cycle": "Chemistry",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. Stuart Russell and Peter Norvig, Artificial Intelligence: A Modern Approach, 4th Edition, Pearson.\n"
            "2. Shambhavi Roy, Clinton Daniel, Manish Agrawal, Fundamentals of Artificial Intelligence, Digital Commons, 2023."
        ),
        "reference_books": "1. Tom Mitchell, Machine Learning, McGraw Hill.",
        "modules": [
            {
                "module_number": 1,
                "title": "Introduction to Artificial Intelligence",
                "description": "What is AI, how AI works, history of AI, advantages and disadvantages, types of AI (Narrow, General, Super), ethical overview.",
            },
            {
                "module_number": 2,
                "title": "Introduction to Prompt Engineering",
                "description": "Evolution of prompt engineering, types of prompts (zero-shot, few-shot, chain-of-thought), prompt structures, tuning LLM outputs.",
            },
            {
                "module_number": 3,
                "title": "Machine Learning Techniques",
                "description": "Supervised, unsupervised, reinforcement learning, regression analysis, classification, clustering, Naive Bayes, neural network fundamentals.",
            },
            {
                "module_number": 4,
                "title": "Trends in AI & Ethical Considerations",
                "description": "AI as a Service (AIaaS), Expert systems, IoT integration with AI, algorithmic bias, privacy, AI regulation frameworks.",
            },
            {
                "module_number": 5,
                "title": "Robotics, Low-Code AI & Industrial Applications",
                "description": "Robotics as AI application, autonomous drones, No-Code/Low-Code AI platforms, applications in healthcare, finance, smart manufacturing.",
            },
        ],
    },
    {
        "code": "B25ESC104",
        "name": "Introduction to Electronics and Communication",
        "cycle": "Chemistry",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. Robert L Boylestad and Louis Nashelsky, Electronic Devices and Circuit Theory, 11th Edition, Pearson, 2013.\n"
            "2. M. Morris Mano, Digital Design, 5th Edition, Prentice Hall of India."
        ),
        "reference_books": "1. Shibu K V, Introduction to Embedded Systems, 2nd Edition, McGraw Hill.",
        "modules": [
            {
                "module_number": 1,
                "title": "Diode Theory & Bipolar Junction Transistors",
                "description": "PN junction diode, load line analysis, half wave and full wave rectification, Zener diode regulator, BJT Common Base and Common Emitter configurations.",
            },
            {
                "module_number": 2,
                "title": "Operational Amplifiers",
                "description": "Op-Amp basics, DC offset, frequency response, differential and common mode, Inverting amplifier, non-inverting amplifier, summing amplifier, integrator, differentiator.",
            },
            {
                "module_number": 3,
                "title": "Number Systems & Digital Logic Circuits",
                "description": "Binary, Octal, Hexadecimal conversions, 1’s & 2’s complements, Boolean algebra theorems, canonical forms, logic gates, Half Adder, Full Adder.",
            },
            {
                "module_number": 4,
                "title": "Communication Systems",
                "description": "Elements of communication system, need for modulation, Amplitude Modulation (AM), Frequency Modulation (FM), Phase Modulation (PM), comparisons.",
            },
            {
                "module_number": 5,
                "title": "Embedded Systems",
                "description": "Embedded systems classification, core architectures: Microprocessors vs Microcontrollers, RISC vs CISC, memory, sensors, actuators, LED, 7-segment displays.",
            },
        ],
    },
    {
        "code": "B25PLB105",
        "name": "Python Programming",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": (
            "1. Allen B. Downey, Think Python: How to Think Like a Computer Scientist, 2nd Edition, O'Reilly Media.\n"
            "2. Reema Thareja, Python Programming: Using Problem Solving Approach, Oxford University Press."
        ),
        "reference_books": "1. Mark Lutz, Learning Python, 5th Edition, O'Reilly Media.",
        "modules": [
            {
                "module_number": 1,
                "title": "Python Basics & Flow of Control",
                "description": "The Python programming language, syntax, runtime, semantic errors, variables, expressions, conditional execution (if-elif-else), loops (while, for).",
            },
            {
                "module_number": 2,
                "title": "Strings & Sequential Data Structures",
                "description": "String traversal, slicing, immutability, string methods, Lists (indexing, slicing, methods), Tuples (packing, unpacking, immutability).",
            },
            {
                "module_number": 3,
                "title": "Dictionaries, NumPy & File Handling",
                "description": "Dictionary operations and methods. NumPy arrays: shape, slicing, broadcasting, dtype. File operations: reading and writing text and CSV files.",
            },
            {
                "module_number": 4,
                "title": "Modules & Standard Libraries",
                "description": "Creating custom modules, namespaces, scope lookup rules, math, random, datetime, sys, and os standard library modules.",
            },
            {
                "module_number": 5,
                "title": "Object-Oriented Programming & Exceptions",
                "description": "Classes, objects, methods, constructors (__init__), inheritance, polymorphism, operator overloading, try-except-finally blocks, custom exceptions.",
            },
        ],
    },
    {
        "code": "B25CSK106",
        "name": "Communication Skills",
        "cycle": "Chemistry",
        "credits": 1,
        "cie": CIE_THEORY_STANDARD,
        "see": "SEE (50 Marks): Written examination for 50 marks. Duration: 2 Hours.",
        "textbooks": "1. Sanjay Kumar & Pushp Lata, Communication Skills, Oxford University Press.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Essential English for Engineers & Process",
                "description": "Communication process, verbal and non-verbal communication, proxemics, chronemics, barriers to communication, word accent and phonetics.",
            },
            {
                "module_number": 2,
                "title": "Workplace Speaking & Group Discussions",
                "description": "Role-play exercises in professional contexts, personal empowerment (PEP talks), group discussion dynamics, presentation strategies.",
            },
            {
                "module_number": 3,
                "title": "Formal Writing & Email Etiquette",
                "description": "Formal letters (enquiry, complaint, orders), reporting voice, structure and drafting of professional emails.",
            },
            {
                "module_number": 4,
                "title": "Digital Communication & Search Strategies",
                "description": "Framing effective search keywords, prompt commands for open AI tools, synchronous communication platforms.",
            },
            {
                "module_number": 5,
                "title": "Professional Listening & Job Interviews",
                "description": "Listening to TED talks, telephone interview etiquette, mock interview simulations, formal vs informal language nuances.",
            },
        ],
    },
    {
        "code": "B25ICK107",
        "name": "Indian Constitution and Engineering Ethics",
        "cycle": "Chemistry",
        "credits": 0,
        "cie": CIE_NCMC_STANDARD,
        "see": SEE_NCMC_STANDARD,
        "textbooks": "1. Durga Das Basu, Introduction to the Constitution of India, LexisNexis.",
        "reference_books": "1. M. Govindarajan, Engineering Ethics, PHI Learning.",
        "modules": [
            {
                "module_number": 1,
                "title": "Introduction to Indian Constitution",
                "description": "Necessity of Constitution, historical background, Preamble, salient features of the Indian Constitution, citizenship.",
            },
            {
                "module_number": 2,
                "title": "Fundamental Rights, Duties & DPSP",
                "description": "Fundamental Rights (Articles 12-35) with restrictions, Directive Principles of State Policy (DPSP), Fundamental Duties (Article 51A).",
            },
            {
                "module_number": 3,
                "title": "Union Executive & Parliament",
                "description": "President, Prime Minister, Union Cabinet, Parliament (Lok Sabha & Rajya Sabha), Parliamentary committees and legislative procedure.",
            },
            {
                "module_number": 4,
                "title": "State Executive, Elections & Amendments",
                "description": "Governor, Chief Minister, Election Commission of India, electoral process, constitutional amendment procedures and emergency provisions.",
            },
            {
                "module_number": 5,
                "title": "Professional & Engineering Ethics",
                "description": "Ethics & values, engineering codes of conduct, whistleblower protection, environmental sustainability ethics, conflict of interest.",
            },
        ],
    },
    CSE_ISE_SEM1[6],  # IDT Lab
]

# 4. ECE (Chemistry Group - Semester 1)
# CONTROLS: Stores the ece sem1 value for this module.
ECE_SEM1 = [
    EEE_SEM1[0],  # B25MEE101 Differential Calculus & Linear Algebra
    {
        "code": "B25CEE102",
        "name": "Chemistry for Emerging Electronics and Futuristic Devices",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. P.C. Jain and Monika Jain, Engineering Chemistry, Dhanpat Rai Publishing.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Electrochemistry & Chemical Sensors",
                "description": "Types of electrodes, concentration cells, Calomel and pH electrodes, electrochemical sensors, conductometric analysis for electronic fabrication.",
            },
            {
                "module_number": 2,
                "title": "Chemical Energy & Battery Technologies",
                "description": "Calorific values, Bomb calorimeter, petroleum cracking, Li-ion batteries, solid-state batteries for futuristic wearable electronics.",
            },
            {
                "module_number": 3,
                "title": "Polymers & Electronic Packaging",
                "description": "Conducting polymers, dielectric polymers, encapsulation materials, printed circuit board (PCB) substrate chemistry.",
            },
            {
                "module_number": 4,
                "title": "Semiconductor Surface Chemistry & Etching",
                "description": "Chemical vapor deposition (CVD), wet and dry etching processes, photoresists, nanofabrication chemistry.",
            },
            {
                "module_number": 5,
                "title": "Optoelectronic Materials & Display Chemistry",
                "description": "Organic light-emitting diodes (OLED), quantum dots, liquid crystal chemistry, photovoltaic materials.",
            },
        ],
    },
    AIML_SEM1[2],  # B25AAK103 AI and Applications
    CSE_ISE_SEM1[3],  # B25ESB104 Electrical Engineering
    {
        "code": "B25PLA105",
        "name": "Introduction to C Programming",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. Reema Thareja, Computer Fundamentals and Programming in C, Oxford University Press.",
        "reference_books": "",
        "modules": CSE_ISE_SEM1[4]["modules"],
    },
    AIML_SEM1[5],  # B25CSK106 Communication Skills
    AIML_SEM1[6],  # B25ICK107 Indian Constitution
    CSE_ISE_SEM1[6],  # IDT Lab
]

# 5. ME / R&A (Chemistry Group - Semester 1)
# CONTROLS: Stores the me sem1 value for this module.
ME_SEM1 = [
    {
        "code": "B25MME101",
        "name": "Multivariable Calculus",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. B.S. Grewal, Higher Engineering Mathematics, Khanna Publishers, 44th Edition.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Differential Calculus & Curvature",
                "description": "Polar curves, angle between radius vector and tangent, pedal equations, curvature and radius of curvature of curves in Cartesian and polar forms.",
            },
            {
                "module_number": 2,
                "title": "Partial Differentiation & Extreme Values",
                "description": "Partial derivatives, total derivative, Jacobians, Taylor’s series for two variables, maxima and minima of functions of two variables.",
            },
            {
                "module_number": 3,
                "title": "Multiple Integrals",
                "description": "Double integrals, change of order of integration, triple integrals, computation of area and volume using multiple integrals.",
            },
            {
                "module_number": 4,
                "title": "Vector Differentiation",
                "description": "Scalar and vector fields, gradient, directional derivative, divergence and curl, solenoidal and irrotational fields.",
            },
            {
                "module_number": 5,
                "title": "Vector Integration & Theorems",
                "description": "Line integrals, surface integrals, volume integrals, Green’s theorem, Stokes’ theorem, Gauss divergence theorem.",
            },
        ],
    },
    {
        "code": "B25CME102",
        "name": "Chemistry for Advanced Metal Protection and Sustainable Energy Systems",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. P.C. Jain and Monika Jain, Engineering Chemistry, Dhanpat Rai Publishing.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Electrochemistry & Corrosion Engineering",
                "description": "Electrode potential, Nernst equation, electrochemical theory of corrosion, galvanic and differential aeration corrosion, cathodic protection.",
            },
            {
                "module_number": 2,
                "title": "Surface Engineering & Metal Coatings",
                "description": "Galvanizing, tinning, electroplating, electroless plating of copper and nickel, anodizing of aluminum for aerospace applications.",
            },
            {
                "module_number": 3,
                "title": "Energy Systems & Biofuels",
                "description": "Solid, liquid and gaseous fuels, determination of calorific value by Bomb calorimeter, biodiesel synthesis and applications.",
            },
            {
                "module_number": 4,
                "title": "Polymers & Engineering Composites",
                "description": "Polymer synthesis, PVC, PMMA, Kevlar fiber composites, carbon fiber reinforced polymers (CFRP) in mechanical structures.",
            },
            {
                "module_number": 5,
                "title": "Lubricants & Industrial Coolants",
                "description": "Classification of lubricants, viscosity, viscosity index, flash and fire points, synthetic lubricants, cutting fluids and coolants.",
            },
        ],
    },
    AIML_SEM1[2],  # B25AAK103 AI and Applications
    AIML_SEM1[3],  # B25ESC104 Electronics and Communication
    ECE_SEM1[4],   # B25PLA105 Introduction to C Programming
    AIML_SEM1[5],  # B25CSK106 Communication Skills
    AIML_SEM1[6],  # B25ICK107 Indian Constitution
    CSE_ISE_SEM1[6],  # IDT Lab
]

# 6. Civil Engineering (CV / CE) (Chemistry Group - Semester 1)
# CONTROLS: Stores the ce sem1 value for this module.
CE_SEM1 = [
    ME_SEM1[0],  # B25MME101 Multivariable Calculus
    {
        "code": "B25CCV102",
        "name": "Chemistry for Sustainable Structures and Material Design",
        "cycle": "Chemistry",
        "credits": 4,
        "cie": CIE_INTEGRATED_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. P.C. Jain and Monika Jain, Engineering Chemistry, Dhanpat Rai Publishing.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Electrochemistry & Energy Systems",
                "description": "Electrode potential, Nernst equation, concentration cell, battery classifications, solar cell materials for zero-energy green buildings.",
            },
            {
                "module_number": 2,
                "title": "Polymers & Construction Sealants",
                "description": "Polymerization, synthesis and applications of PVC, PMMA, Kevlar, epoxy resins in structural repair and waterproofing sealants.",
            },
            {
                "module_number": 3,
                "title": "Cement & Geopolymer Concrete",
                "description": "Cement composition, wet manufacturing process, setting and hardening reactions, geopolymer concrete, fly ash utilization.",
            },
            {
                "module_number": 4,
                "title": "Metals, Alloys & Structural Corrosion",
                "description": "Ferrous and non-ferrous metals, wrought iron, steel alloys, rebar corrosion mechanisms in concrete, anti-corrosive coatings.",
            },
            {
                "module_number": 5,
                "title": "Water Chemistry & Environmental Quality",
                "description": "Water quality parameters (turbidity, hardness, DO, BOD, COD), water softening by reverse osmosis, sewage treatment.",
            },
        ],
    },
    AIML_SEM1[2],  # B25AAK103 AI and Applications
    {
        "code": "B25ESD104",
        "name": "Introduction to Mechanical Engineering",
        "cycle": "Chemistry",
        "credits": 3,
        "cie": CIE_THEORY_STANDARD,
        "see": SEE_STANDARD,
        "textbooks": "1. K. R. Gopalakrishna, Elements of Mechanical Engineering, Subhas Publications.",
        "reference_books": "",
        "modules": [
            {
                "module_number": 1,
                "title": "Introduction to Mechanical Engineering Streams",
                "description": "Streams in mechanical engineering, role of engineers in real-world problems, energy conversion and sustainability.",
            },
            {
                "module_number": 2,
                "title": "Engines & Insight into Future Mobility",
                "description": "Petrol and diesel engines, working of 4-stroke engines, Electric and Hybrid Vehicles, EV powertrains and charging systems.",
            },
            {
                "module_number": 3,
                "title": "Engineering Materials & Composites",
                "description": "Ferrous and non-ferrous metals, composite materials, constituents and applications in mechanical and civil infrastructure.",
            },
            {
                "module_number": 4,
                "title": "Manufacturing Overview & Machine Tools",
                "description": "Welding, soldering, brazing, introduction to lathe, drilling, milling, additive manufacturing (3D printing).",
            },
            {
                "module_number": 5,
                "title": "Automation Technology & Mechatronics",
                "description": "Types and elements of automation, introduction to mechatronics systems, sensors and industrial robotics.",
            },
        ],
    },
    ECE_SEM1[4],   # B25PLA105 Introduction to C Programming
    AIML_SEM1[5],  # B25CSK106 Communication Skills
    AIML_SEM1[6],  # B25ICK107 Indian Constitution
    CSE_ISE_SEM1[6],  # IDT Lab
]


# CONTROLS: Stores the branch curriculum value for this module.
BRANCH_CURRICULUM = {
    "CSE": CSE_ISE_SEM1,
    "ISE": CSE_ISE_SEM1,
    "EEE": EEE_SEM1,
    "AIML": AIML_SEM1,
    "ECE": ECE_SEM1,
    "ME": ME_SEM1,
    "CE": CE_SEM1,
    "DS": [],
}


# CONTROLS: Return curriculum subject options grouped by branch and semester.
def subject_catalog_data():
    """Return curriculum subject options grouped by branch and semester."""
    # CONTROLS: Stores the catalog value for the subject catalog data workflow.
    catalog = {
        branch: {f"Sem {number}": [] for number in range(1, 9)}
        for branch in BRANCH_CURRICULUM
    }
    for branch, courses in BRANCH_CURRICULUM.items():
        # CONTROLS: Stores the sem 1 value for the subject catalog data workflow.
        catalog[branch]["Sem 1"] = [
            {
                "code": course["code"],
                "name": course["name"],
                "modules": [
                    {
                        "number": module["module_number"],
                        "title": module["title"],
                    }
                    for module in course["modules"]
                ],
            }
            for course in courses
        ]
    # CONTROLS: Stores the cv value for the subject catalog data workflow.
    catalog["CV"] = {
        semester: [subject.copy() for subject in subjects]
        for semester, subjects in catalog["CE"].items()
    }
    return catalog



# CONTROLS: Adds the initial branch, subject, and module records to the database.
def seed_curriculum_data():
    """Seed official RRCE 2025 Scheme (Academic Year 2026-27) Semester 1 data."""
    # 1. Seed Branches
    for b in BRANCHES_DATA:
        # CONTROLS: Stores the existing value for the seed curriculum data workflow.
        existing = db.session.get(Branch, b["code"])
        if not existing:
            db.session.add(Branch(code=b["code"], name=b["name"], is_active=True))
    db.session.commit()


    for b_code, course_list in BRANCH_CURRICULUM.items():
        for c in course_list:
            # CONTROLS: Stores the unique sub code value for the seed curriculum data workflow.
            unique_sub_code = f"{c['code']}-{b_code}"
            # CONTROLS: Stores the subject value for the seed curriculum data workflow.
            subject = Subject.query.filter_by(code=unique_sub_code).first()
            if not subject:
                # CONTROLS: Stores the subject value for the seed curriculum data workflow.
                subject = Subject(
                    code=unique_sub_code,
                    name=c["name"],
                    branch_code=b_code,
                    semester=1,
                    cycle=c["cycle"],
                    credits=c["credits"],
                )
                db.session.add(subject)
                db.session.flush()

            # Seed 5 modules
            for m in c["modules"]:
                # CONTROLS: Stores the existing mod value for the seed curriculum data workflow.
                existing_mod = Module.query.filter_by(
                    subject_id=subject.id,
                    module_number=m["module_number"],
                ).first()
                if not existing_mod:
                    db.session.add(
                        Module(
                            subject_id=subject.id,
                            module_number=m["module_number"],
                            title=m["title"],
                            description=m["description"],
                        )
                    )

            # Seed SyllabusDetail
            if not subject.syllabus_detail:
                db.session.add(
                    SyllabusDetail(
                        subject_id=subject.id,
                        cie_pattern=c.get("cie", CIE_THEORY_STANDARD),
                        see_pattern=c.get("see", SEE_STANDARD),
                        textbooks=c.get("textbooks", ""),
                        reference_books=c.get("reference_books", ""),
                    )
                )

    db.session.commit()
    print("RRCE 2025 Scheme Semester 1 Curriculum populated successfully!")
