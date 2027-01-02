# Akira Sales

A Streamlit-based web application for uploading and managing sales data, product costs, and other costs to Azure Data Lake Storage (ADLS). The application provides an intuitive interface for data uploads, month-end closing job executions, and a sales overview dashboard built from gold-layer data. All data is stored in Parquet format for optimal performance and cost efficiency.

## Features

- **Sales Data Upload**: Upload sales spreadsheets to ADLS bronze layer
- **Dashboard**: Sales overview with KPIs, cost tables, and a daily sales chart from gold-layer closing data
- **Cost Management**: Upload product costs and other costs separately
- **Job Execution**: Execute month-end closing processes via Databricks jobs
- **Data Validation**: Preview and validate uploaded data before processing
- **Azure Integration**: Seamless integration with Azure Data Lake Storage (ADLS)
- **Automated Data Processing**: Databricks jobs automate client data transformations using medallion architecture

## Dashboard

The **Akira ~ Dashboard** page (`/dashboard`) recreates the Power BI sales overview inside Streamlit. It reads curated closing data from ADLS and recalculates the same financial measures used in the report.

### Data source

The dashboard loads Parquet files from Azure Data Lake Storage Gen2:

- **Gold layer**: `sales`, `products_per_sale`, and `other_costs`
- **Config layer**: monthly tax rates (`taxes`)

Month-end closing must have already written gold partitions. If no sales files are found, the page asks the user to run the closing process first. Loaded tables are cached by Streamlit.

### Filters

- **Ano**, **Trimestre**, and **Mês** multi-select slicers. On first load, the latest sale date sets the default year, quarter, and month.
- Clicking a bar on the daily chart filters KPIs and cost tables to that day. **Limpar dia selecionado** restores the period view.
- When a day is selected, other costs are prorated by the share of selected days over all sale days in the dataset.

### Indicators

| Indicator | What it shows |
| --- | --- |
| Faturamento Bruto | Sum of product revenue and the count of sales |
| Cancelamentos e Devoluções | Count, amount, and percentage of cancellations and refunds |
| Faturamento Bruto NF | Gross revenue minus cancellations and refunds |
| Imposto Estimado | Faturamento Bruto NF multiplied by the monthly tax rate |
| Repasse MeLi | Platform payout (`total_vendas`) |
| Faturamento Líquido | Repasse MeLi minus estimated tax |
| Lucro | **Bruto**: net revenue minus production costs and other costs marked to include in profit. **Líquido**: net revenue minus production costs and all other costs |
| Margem de Lucro | Gross and net profit divided by Faturamento Bruto NF |

Hovering a KPI card shows the measure definition.

### Tables and chart

- **Custos de Produção**: quantity and production cost by product category, with a pinned total row
- **Outros Custos**: other operational costs grouped by description, with a pinned total row
- **Valor Vendido por Dia**: daily gross revenue bars
  - **Geral**: the chart fits the page width
  - **Detalhada**: one bar per day, with horizontal scroll when the period is long

## Data Processing Pipeline

The application uses **Databricks jobs** to automate data processing workflows with client data. All processed data is stored in Azure Data Lake Storage (ADLS) following the **medallion architecture** (bronze, silver, gold layers).

### Automation Workflow

The Databricks jobs execute a 3-step automated process:

1. **Transform Sales Sheet into DataFrame**: Convert uploaded sales spreadsheets into structured DataFrames for processing
2. **Clean Sales Sheet**: Apply data cleaning operations to ensure data quality and consistency
3. **Identify Products per Sale**: Extract and identify individual products associated with each sale transaction

### Medallion Architecture

Data flows through three layers in ADLS:

- **Bronze Layer**: Raw, unprocessed data as uploaded from the Streamlit application
- **Silver Layer**: Cleaned and validated data after the transformation and cleaning steps
- **Gold Layer**: Final curated data with products identified per sale, ready for analytics and reporting

This architecture ensures data quality, traceability, and enables incremental processing while maintaining the raw data for audit purposes.

### Data Storage Format: Parquet

All treated data in ADLS is stored in **Parquet format** instead of traditional tabular files (CSV, Excel). This choice provides significant advantages for data processing and analytics:

#### Why Parquet?

- **Columnar Storage**: Data is stored column-wise rather than row-wise, enabling efficient column pruning and reducing I/O when querying specific columns
- **Compression**: Advanced compression algorithms (Snappy, Gzip, LZ4) significantly reduce storage costs and improve read/write performance
- **Schema Evolution**: Supports schema changes over time without breaking existing data, essential for evolving business requirements
- **Type Safety**: Preserves data types (dates, decimals, etc.) without conversion issues common in CSV files
- **Performance**: Optimized for analytical workloads, enabling faster queries and aggregations in Databricks
- **Compatibility**: Native support in Databricks, Spark, and most modern data processing frameworks
- **Partitioning**: Efficient partitioning strategies enable faster data filtering and processing at scale

By using Parquet, the pipeline achieves better performance, lower storage costs, and improved data quality compared to traditional tabular file formats.

## Prerequisites

- Python 3.10 or higher
- [uv](https://github.com/astral-sh/uv) package manager
- Docker and Docker Compose (optional, for containerized deployment)
- Azure and Databricks credentials configured (for ADLS and Databricks Notebooks and Jobs access)

## Project Structure

```
streamlit/
├── app/
│   ├── Home.py                 # Login gate and navigation
│   ├── assets/
│   │   ├── icons/
│   │   └── texts/
│   ├── components/             # Reusable UI components
│   │   ├── fechamento_dashboard.py
│   │   └── prod_table_width/   # Measures the production-cost table width
│   └── views/                  # uploads, opcoes, execucao, analise_fechamento
├── scripts/
│   ├── render_secrets.py       # Builds .streamlit/secrets.toml
│   └── run.sh                  # Starts the app
├── src/
│   ├── services/               # ADLS client, jobs, read, save, treat, dashboard data and measures
│   └── utils/                  # Constants and helpers
├── .dockerignore
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

## Installation

### Local Development

1. **Clone the repository** (if applicable):
   ```bash
   git clone https://github.com/yzhakzalmom/akira_sales.git
   cd akira_sales/streamlit
   ```

2. **Install dependencies using uv**:
   ```bash
   uv venv
   uv run pip install -e .
   source .venv/Scripts/activate
   ```

3. **Configure environment variables**:
   Create a `.env` file with your Azure and Databricks credentials based on `.env.example` file

4. **Run the application**:
   ```bash
   ./scripts/run.sh
   ```

5. **Access the application**:
   Open your browser and navigate to `http://localhost:8501`

## Docker Deployment

### Build and Run with Docker Compose

The easiest way to run the application in a containerized environment:

```bash
docker compose up --build
```

This will:
- Build the Docker image
- Start the container
- Expose the application on port `8501` (mapped to container port 8501)

Access the application at: `http://localhost:8501`

### Build Docker Image Manually

```bash
docker build -t streamlit-app:v1 .
```

### Run Docker Container

```bash
docker run -p 8501:8501 streamlit-app:v1
```

## Azure App Services Deployment

This application is deployed to **Azure App Services** for production hosting. The Dockerfile is optimized for Azure environments:

- Listens on `0.0.0.0` for proper network binding
- Exposes port 8501 for Streamlit
- Uses multi-stage build approach with `uv` for efficient package management

### Deployment Steps

1. **Build and push the image to Azure Container Registry (ACR)**:
   ```bash
   az acr build --registry <your-registry-name> --image streamlit-app:v1 .
   ```

2. **Deploy to Azure App Services**:
   - Configure Azure App Service to use the container image from ACR
   - Set up continuous deployment (CD) for automatic updates
   - Configure environment variables in Azure App Service settings
   - Use Azure Portal or Azure CLI to deploy and manage the application

### Azure App Services Benefits

- **Managed Service**: Automatic scaling, patching, and monitoring
- **Integration**: Seamless integration with other Azure services (ADLS, Databricks)
- **Cost-Effective**: Pay only for the resources you use with flexible pricing tiers
- **Security**: Built-in authentication, SSL certificates, and network isolation options

## Usage

### Uploading Sales Data

1. Navigate to the main page
2. Use the **"Planilha de Vendas"** section to upload your sales spreadsheet
3. Preview the data to ensure correctness
4. Select the month and year for the data
5. Click upload to send the file to ADLS

### Uploading Costs

1. Use the **"Custos com produtos"** section for product costs
2. Use the **"Outros Custos"** section for other operational costs
3. Fill in the required fields (description, cost, month, year)
4. Upload to ADLS

### Job Execution

1. Navigate to the **"Execução"** page
2. Configure the files for month-end closing
3. Execute the closing process

### Dashboard

1. Sign in with Microsoft and open **"Akira ~ Dashboard"** after month-end closing has written gold-layer files
2. Filter by year, quarter, and month
3. Review KPIs, production costs, other costs, and daily sales
4. Click a day on the chart to inspect that date, then clear the selection to return to the period view

## Development

### Project Dependencies

The project uses modern Python packaging with `pyproject.toml`. Main dependencies include:

- **Streamlit**: Web framework for the UI
- **Pandas**: Data manipulation and analysis
- **Altair**: Daily sales chart on the dashboard (installed with Streamlit)
- **Azure Storage File Datalake**: Azure ADLS integration
- **Azure Identity**: Authentication for Azure services

See `pyproject.toml` for the complete list of dependencies.

### Adding New Dependencies

To add a new dependency:

1. Update `pyproject.toml` with the new package
2. Reinstall the package:
   ```bash
   uv run pip install -e .
   ```

### Code Structure

- **Views** (`app/views/`): Page renderers, including `analise_fechamento.py` for the dashboard
- **Components** (`app/components/`): Reusable Streamlit components, including `fechamento_dashboard.py`
- **Services** (`src/services/`): Business logic, ADLS client, data operations, plus `fechamento_data.py` (gold/config loading) and `fechamento_metrics.py` (filters and measures)
- **Utils** (`src/utils/`): Constants and helper functions

## Environment Variables

The application required environment variables are described in `.env.example`

## Troubleshooting

### Port Already in Use

If port 8501 is already in use, you can change the port in the Streamlit command:
```bash
./scripts/run.sh --server.port 8502
```

Or modify the port mapping in `docker-compose.yml`:
```yaml
ports:
  - "8082:8501"
```

### Docker Build Issues

If you encounter issues building the Docker image:

1. Ensure you have the latest version of Docker
2. Check that all required files are present (not ignored by `.dockerignore`)
3. Verify the `pyproject.toml` file is valid

### Azure Connection Issues

If you're having trouble connecting to Azure ADLS:

1. Verify your Azure credentials are correctly configured
2. Check network connectivity and firewall rules
3. Ensure your Azure service principal or managed identity has the necessary permissions

## Contributing

1. Create a feature branch
2. Make your changes
3. Test locally using `./scripts/run.sh`
4. Submit a pull request

## Support

For issues and questions, please [create an issue](https://github.com/yzhakzalmom/akira_sales/issues) or contact the development team.

