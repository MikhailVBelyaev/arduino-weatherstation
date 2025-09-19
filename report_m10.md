# m10 Kafka Basics Homework.
# Create Clickstream Data Analysis Pipeline Using ksqlDB in Confluent Platform.
1. docker-compose ps status command to ensure that everything has started correctly:
![alt text](report_images/docker-compose_ps.png)
2. Launch the ksqlDB CLI:
![alt text](report_images/Launch_ksqlDB_CLI.png)
3. Run the script create-connectors.sql that executes the ksqlDB statements to create three source connectors for generating mock data.
![alt text](report_images/create-connectors.png)
4. Go to Confluent Control Center UI at http://localhost:9021 and view the three kafka-connect-datagen source connectors created with the ksqlDB CLI.
![alt text](report_images/datagen_source_connectors.png)
5. Load the statements.sql file that runs the tutorial app.
![alt text](report_images/run_statements_tutorial_app.png)
6. Verify the data. Go to Confluent Control Center UI at http://localhost:9021, and view the ksqlDB view "Flow".
![alt text](report_images/verify_Flow.png)
7. Send the ksqlDB tables to Elasticsearch and Grafana.
Elasticsearch:
![alt text](report_images/ksqlDB_to_Elasticsearch.png)
Grafana:
![alt text](report_images/ksqlDB_to_Grafana.png)
8. Load the dashboard into Grafana.
![alt text](report_images/load_dashboard_into_Grafana.png)
9. Navigate to the Grafana dashboard at http://localhost:3000. Enter the username and password as "user" and "user". Then navigate to the "Clickstream Analysis Dashboard".
![alt text](report_images/Grafana_clickstream_dashboard.png)
10. In the Confluent Control Center UI at http://localhost:9021, again view the running connectors. The three kafka-connect-datagen source connectors were created with the ksqlDB CLI, and the seven Elasticsearch sink connectors were created with the ksqlDB REST API.
![alt text](report_images/connect_with_seven_Elasticsearch_sink.png)

Results: 
1. 400 error status alert HAVING count(*)>5:
![alt text](report_images/result_1.png)
2. Stream-Table JOIN on Clickstream and Web_Users:
![alt text](report_images/result_2.png)
3. User Sessionisation - resource hits:
![alt text](report_images/result_3.png)
4. Page Views using LIKE filtering:
![alt text](report_images/result_4.png)
5. Count all Events grouped by time bucket:
![alt text](report_images/result_5.png)
6. TABLE-STREAM JOIN between ClickStream and Codes Table:
![alt text](report_images/result_6.png)


