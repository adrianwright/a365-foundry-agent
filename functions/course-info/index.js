const { app } = require("@azure/functions");

app.http("course-info", {
    methods: ["GET"],
    authLevel: "anonymous",
    route: "course-info",
    handler: async () => ({
        jsonBody: {
            course: "Algebra 2",
            source: "static-demo",
            courseCode: "ALG2-DEMO",
            level: "High school",
            topics: ["quadratics", "sequences"],
            prerequisites: ["Algebra 1"],
            learningObjectives: [
                "Factor quadratic expressions and solve quadratic equations",
                "Identify arithmetic and geometric sequences"
            ]
        }
    })
});
