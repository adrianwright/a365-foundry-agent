param location string
param functionLocation string
param gatewayName string
param foundryAccountName string
param modelDeploymentName string
param modelVersion string
param projectPrincipalId string
param principalId string
@allowed(['User', 'ServicePrincipal'])
param principalType string
@secure()
param applicationInsightsConnectionString string

var aiUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '53ca6127-db72-4b80-b1b0-d745d6d5456d')
var gatewayModelsUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'a6b68e3d-a1f0-4c60-8678-237c050cf4ea')

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: foundryAccountName
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' existing = {
  parent: foundry
  name: modelDeploymentName
}

// Preview gateway resource types are not yet available in the Bicep type catalog.
#disable-next-line BCP081
resource gateway 'Microsoft.ApiManagement/aigateways@2025-09-01-preview' = {
  name: gatewayName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  sku: {
    name: 'Standard'
  }
  properties: {}
}

#disable-next-line BCP081
resource workspace 'Microsoft.ApiManagement/aigateways/workspaces@2025-09-01-preview' existing = {
  parent: gateway
  name: 'default'
}

resource gatewayFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, gateway.id, aiUserRole)
  scope: foundry
  properties: {
    principalId: gateway.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: aiUserRole
  }
}

#disable-next-line BCP081
resource provider 'Microsoft.ApiManagement/aigateways/workspaces/modelProviders@2025-09-01-preview' = {
  parent: workspace
  name: 'foundry'
  dependsOn: [
    gatewayFoundryUser
  ]
  properties: {
    kind: 'Foundry'
    displayName: 'Algebra 2 Foundry models'
    foundry: {
      endpoint: foundry.properties.endpoint
      resourceIds: [
        foundry.id
      ]
      authentication: {
        kind: 'ManagedIdentity'
        managedIdentity: {
          resource: 'https://cognitiveservices.azure.com/'
        }
      }
    }
  }
}

#disable-next-line BCP081
resource catalogModel 'Microsoft.ApiManagement/aigateways/workspaces/modelProviders/models@2025-09-01-preview' = {
  parent: provider
  name: modelDeploymentName
  properties: {
    displayName: modelDeploymentName
    apiFormat: 'OpenAIChatCompletions'
    supportedEndpoints: [
      '/openai/v1/chat/completions'
      '/openai/v1/responses'
    ]
    deployment: {
      resourceId: model.id
      modelName: modelDeploymentName
      modelVersion: modelVersion
    }
  }
}

#disable-next-line BCP081
resource alias 'Microsoft.ApiManagement/aigateways/workspaces/aliases@2025-09-01-preview' = {
  parent: workspace
  name: 'algebra2-tutor'
  properties: {
    aliasName: 'algebra2-tutor'
    backendModels: [
      {
        resourceId: catalogModel.id
        priority: 0
        weight: 100
      }
    ]
  }
}

resource developerGatewayUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(alias.id, principalId, gatewayModelsUserRole)
  scope: alias
  properties: {
    principalId: principalId
    principalType: principalType
    roleDefinitionId: gatewayModelsUserRole
  }
}

resource projectGatewayUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(alias.id, projectPrincipalId, gatewayModelsUserRole)
  scope: alias
  properties: {
    principalId: projectPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: gatewayModelsUserRole
  }
}

module mcpTools './mcp-tools.bicep' = {
  name: 'course-info-mcp'
  params: {
    location: functionLocation
    gatewayName: gateway.name
    gatewayPrincipalId: gateway.identity.principalId
    projectPrincipalId: projectPrincipalId
    principalId: principalId
    principalType: principalType
    applicationInsightsConnectionString: applicationInsightsConnectionString
  }
}

output resourceId string = gateway.id
output endpoint string = 'https://${gateway.properties.frontend.defaultHostname}/'
output modelAlias string = alias.properties.aliasName
output mcpEndpoint string = mcpTools.outputs.mcpEndpoint
output staticDataFunctionEndpoint string = mcpTools.outputs.functionEndpoint
output staticDataApiClientId string = mcpTools.outputs.apiClientId
