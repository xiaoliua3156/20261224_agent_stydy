FROM maven:3.9.6-eclipse-temurin-17 AS build
WORKDIR /work
COPY pom.xml .
COPY src src
RUN mvn -B -DskipTests package
FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=build /work/target/text2sql-java-validation-1.0.0.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java","-Xmx640m","-jar","app.jar"]
