using System.ClientModel;

namespace Lunate.Ai.Tests;

/// <summary>
/// The embeddings failure seam: only a 400 whose provider message names the input length is
/// recoverable by splitting, and the provider's own response-body message reaches the model.
/// </summary>
public sealed class ProviderErrorDetailsTests
{
    [Theory]
    [InlineData("Invalid 'input[55]': maximum input length is 8192 tokens.")]
    [InlineData("This model's maximum context length is 8192 tokens.")]
    [InlineData("the input is too many tokens")]
    public void An_input_length_400_is_recognized(string providerMessage)
    {
        Assert.True(
            ProviderErrorDetails.IsInputLength(
                Failure(400, """{"error":{"message":""" + $"\"{providerMessage}\"" + "}}")
            )
        );
    }

    [Fact]
    public void A_400_about_something_else_is_not_an_input_length_failure()
    {
        Assert.False(
            ProviderErrorDetails.IsInputLength(
                Failure(400, """{"error":{"message":"Incorrect API key provided."}}""")
            )
        );
        Assert.False(
            ProviderErrorDetails.IsInputLength(
                Failure(401, """{"error":{"message":"maximum input length is 8192 tokens"}}""")
            )
        );
    }

    [Fact]
    public void The_provider_message_is_taken_from_the_response_body()
    {
        string message = ProviderErrorDetails.Describe(
            Failure(
                400,
                """{"error":{"message":"Invalid 'input[55]': maximum input length is 8192 tokens.","type":"invalid_request_error"}}"""
            )
        );

        Assert.Equal(
            "Invalid 'input[55]': maximum input length is 8192 tokens.",
            message,
            StringComparer.Ordinal
        );
    }

    [Fact]
    public void A_plain_body_stands_in_when_it_is_not_json()
    {
        Assert.Equal(
            "upstream rejected the input",
            ProviderErrorDetails.Describe(Failure(502, "upstream rejected the input")),
            StringComparer.Ordinal
        );
    }

    [Fact]
    public void A_failure_without_a_provider_response_keeps_its_own_message()
    {
        Assert.Equal(
            "connection refused",
            ProviderErrorDetails.Describe(new HttpRequestException("connection refused")),
            StringComparer.Ordinal
        );
    }

    private static ClientResultException Failure(int status, string body) =>
        new("HTTP 400 (: )", new FakeProviderResponse(status, body), null);
}
