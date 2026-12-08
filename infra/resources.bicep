param location string
param functionLocation string
param principalId string
param principalType string
param modelName string
param modelVersion string
param modelCapacity int
param applicationInsightsConnectionName string = ''

var suffix = uniqueString(resourceGroup().id)
var gatewayName = 'aigw-${suffix}'
var searchReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '1407120a-92aa-4202-b7e9-c0e197c71c8f')
var searchContributorRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7ca78c08-252a-4471-8644-bb5ff32d4ba0')
var searchDataContributorRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '8ebe5a00-799e-43f5-93ac-243d3dce84a7')
var aiUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '53ca6127-db72-4b80-b1b0-d745d6d5456d')
var openAiUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd')
var logAnalyticsReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '73c42c96-874c-492b-b04d-ab87d138a893')
var monitoringReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '43d0d8ad-25c7-4714-9337-8ba259a9fe05')

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'logs-${suffix}'
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

resource applicationInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-${suffix}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
  }
}

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: 'foundry-${suffix}'
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: 'foundry-${suffix}'
    allowProjectManagement: true
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: foundry
  name: 'algebra2'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'Algebra 2 curriculum tutor'
    description: 'A tutor grounded in a Foundry IQ knowledge base.'
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundry
  name: modelName
  // Foundry rejects concurrent project and model operations on the same account.
  dependsOn: [
    project
  ]
  sku: {
    name: 'GlobalStandard'
    capacity: modelCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
}

resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: 'search-${suffix}'
  location: location
  sku: {
    name: 'basic'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'Default'
    disableLocalAuth: true
    publicNetworkAccess: 'enabled'
    semanticSearch: 'free'
  }
}

resource searchConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: search.name
  properties: {
    category: 'CognitiveSearch'
    authType: 'AAD'
    target: 'https://${search.name}.search.windows.net/'
    isSharedToAll: false
    metadata: {
      ApiType: 'Azure'
      ResourceId: search.id
      displayName: search.name
      type: 'azure_ai_search'
    }
  }
}

resource applicationInsightsConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: empty(applicationInsightsConnectionName) ? applicationInsights.name : applicationInsightsConnectionName
  properties: {
    category: 'AppInsights'
    authType: 'ApiKey'
    target: applicationInsights.id
    isSharedToAll: true
    credentials: {
      key: applicationInsights.properties.ConnectionString
    }
    metadata: {
      ApiType: 'Azure'
      ResourceId: applicationInsights.id
    }
  }
}

resource projectLogAnalyticsReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(applicationInsights.id, project.id, logAnalyticsReaderRole)
  scope: applicationInsights
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: logAnalyticsReaderRole
  }
}

resource projectMonitoringReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(applicationInsights.id, project.id, monitoringReaderRole)
  scope: applicationInsights
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: monitoringReaderRole
  }
}

resource developerSearchService 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, principalId, searchContributorRole)
  scope: search
  properties: {
    principalId: principalId
    principalType: principalType
    roleDefinitionId: searchContributorRole
  }
}

resource developerSearchData 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, principalId, searchDataContributorRole)
  scope: search
  properties: {
    principalId: principalId
    principalType: principalType
    roleDefinitionId: searchDataContributorRole
  }
}

resource projectSearchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, project.id, searchReaderRole)
  scope: search
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: searchReaderRole
  }
}

resource developerAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, principalId, aiUserRole)
  scope: foundry
  properties: {
    principalId: principalId
    principalType: principalType
    roleDefinitionId: aiUserRole
  }
}

resource projectModelUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, project.id, openAiUserRole)
  scope: foundry
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: openAiUserRole
  }
}

module aiGateway './ai-gateway.bicep' = {
  name: 'ai-gateway'
  params: {
    location: location
    gatewayName: gatewayName
    functionLocation: functionLocation
    applicationInsightsConnectionString: applicationInsights.properties.ConnectionString
    foundryAccountName: foundry.name
    modelDeploymentName: model.name
    modelVersion: modelVersion
    projectPrincipalId: project.identity.principalId
    principalId: principalId
    principalType: principalType
  }
}

resource gatewayModelConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: '${gatewayName}-model-gateway'
  properties: {
    category: 'ApiManagement'
    target: '${aiGateway.outputs.endpoint}default/models/openai/v1'
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    audience: 'https://azure-api.net/aigateway'
    isSharedToAll: false
    metadata: {
      apimResourceKind: 'AiGateway'
      apimResource: string({
        id: aiGateway.outputs.resourceId
        name: gatewayName
        gatewayUrl: aiGateway.outputs.endpoint
        location: location
        subscriptionId: subscription().subscriptionId
        resourceGroup: resourceGroup().name
      })
      deploymentInPath: 'false'
      inferenceAPIVersion: ''
      upstreamSurface: 'responses'
      models: string([
        {
          name: aiGateway.outputs.modelAlias
          properties: {
            model: {
              name: modelName
              version: modelVersion
              format: 'OpenAI'
            }
          }
        }
      ])
    }
  }
}

output searchEndpoint string = 'https://${search.name}.search.windows.net'
output projectEndpoint string = 'https://${foundry.name}.services.ai.azure.com/api/projects/${project.name}'
output modelDeploymentName string = model.name
output agentModel string = '${gatewayModelConnection.name}/${aiGateway.outputs.modelAlias}'
output projectResourceId string = project.id
output applicationInsightsResourceId string = applicationInsights.id
output applicationInsightsConnectionString string = applicationInsights.properties.ConnectionString
output aiGatewayResourceId string = aiGateway.outputs.resourceId
output aiGatewayEndpoint string = aiGateway.outputs.endpoint
output aiGatewayModel string = aiGateway.outputs.modelAlias
output aiGatewayMcpEndpoint string = aiGateway.outputs.mcpEndpoint
output staticDataFunctionEndpoint string = aiGateway.outputs.staticDataFunctionEndpoint
output staticDataApiClientId string = aiGateway.outputs.staticDataApiClientId
