"""Supported technology stacks for AI Website Builder.

The builder supports standard web technologies by default for simple sites,
while retaining modern frameworks for complex interactive applications.
"""

STACKS = {
    "frontend": {
        "HTML, CSS and JavaScript": {
            "id": "html_css_js",
            "description": (
                "Standard browser-native website using semantic HTML, modern CSS "
                "and vanilla JavaScript. Preferred for landing pages, portfolios, "
                "brochure sites and straightforward business websites."
            ),
        },
        "React": {
            "id": "react",
            "description": (
                "Component-based frontend using React and Vite. Suitable for "
                "interactive applications, e-commerce storefronts and dashboards."
            ),
        },
        "Next.js": {
            "id": "nextjs",
            "description": (
                "React framework with routing, server rendering and SEO features. "
                "Suitable for larger content, commerce and SaaS applications."
            ),
        },
        "Vue": {
            "id": "vue",
            "description": "Progressive frontend framework using Vue and Vite.",
        },
        "Angular": {
            "id": "angular",
            "description": "TypeScript-based frontend framework for larger applications.",
        },
    },
    "backend": {
        "No backend (standalone website)": {
            "id": "none",
            "description": "No server. Use only for standalone Quick Website projects.",
        },
        "Node.js + Express": {
            "id": "node_express",
            "description": "JavaScript backend using Node.js and Express.",
        },
        "Python + FastAPI": {
            "id": "fastapi",
            "description": "Python API framework for typed REST APIs and async services.",
        },
        "Python + Django": {
            "id": "django",
            "description": "Full-featured Python backend with ORM and admin capabilities.",
        },
        "Java + Spring Boot": {
            "id": "spring_boot",
            "description": "Java backend framework for enterprise applications.",
        },
    },
    "database": {
        "No database (standalone website)": {
            "id": "none",
            "description": "No persistent database. Use only for standalone Quick Website projects.",
        },
        "MongoDB": {
            "id": "mongodb",
            "description": "NoSQL document database.",
        },
        "PostgreSQL": {
            "id": "postgresql",
            "description": "Relational SQL database.",
        },
        "MySQL": {
            "id": "mysql",
            "description": "Relational SQL database.",
        },
        "SQLite": {
            "id": "sqlite",
            "description": "Lightweight relational database for small deployments and prototypes.",
        },
        "Firebase": {
            "id": "firebase",
            "description": "Managed application backend and database services.",
        },
        "Supabase": {
            "id": "supabase",
            "description": "Managed PostgreSQL platform with application APIs.",
        },
        "AI choose": {
            "id": "auto",
            "description": "Let the AI select a suitable database.",
        },
    },
}

VALID_FRONTENDS = {item["id"] for item in STACKS["frontend"].values()}
VALID_BACKENDS = {item["id"] for item in STACKS["backend"].values()}
VALID_DATABASES = {item["id"] for item in STACKS["database"].values()}
