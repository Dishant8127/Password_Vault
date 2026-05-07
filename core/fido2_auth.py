import os
import platform

def get_fido2_client(win_id=None):
    try:
        from fido2.client import DefaultClientDataCollector
        from fido2.client.windows import WindowsClient
        
        # Initialize collector
        # A verify function is optional, DefaultClientDataCollector uses a default one.
        collector = DefaultClientDataCollector("https://passwordvault.local")
        
        client = WindowsClient(collector, handle=win_id)
        return client
    except Exception as e:
        print(f"Failed to initialize FIDO2 WindowsClient: {e}")
        return None


def make_fido2_credential(win_id=None):
    """
    Returns credential_data (bytes) if successful, raises Exception if failed/cancelled.
    """
    from fido2.webauthn import (
        PublicKeyCredentialRpEntity,
        PublicKeyCredentialUserEntity,
        UserVerificationRequirement,
    )
    from fido2.server import Fido2Server
    
    client = get_fido2_client(win_id)
    if not client:
        raise Exception("FIDO2 (Windows Hello) is not supported or not running as Administrator if required by OS.")
        
    rp = PublicKeyCredentialRpEntity(id="passwordvault.local", name="Password Vault")
    user = PublicKeyCredentialUserEntity(id=b"local_user", name="Local User")
    
    server = Fido2Server(rp)
    
    create_options, state = server.register_begin(
        user=user,
        credentials=[],
        user_verification=UserVerificationRequirement.DISCOURAGED,
    )
    
    try:
        # Prompt user to touch key (blocking call, WindowsClient handles UI natively)
        result = client.make_credential(create_options["publicKey"])
        
        auth_data = server.register_complete(
            state, 
            result
        )
        
        # Return the raw credential data bytes
        return auth_data.credential_data
    except Exception as e:
        print(f"FIDO2 registration failed or cancelled: {e}")
        raise e


def verify_fido2_credential(credential_data_bytes, win_id=None):
    """
    Verifies the given FIDO2 credential.
    credential_data_bytes is the stored bytes.
    Returns True if successful, False otherwise.
    """
    from fido2.webauthn import (
        PublicKeyCredentialRpEntity,
        UserVerificationRequirement,
        AttestedCredentialData
    )
    from fido2.server import Fido2Server
    
    client = get_fido2_client(win_id)
    if not client:
        return False
        
    rp = PublicKeyCredentialRpEntity(id="passwordvault.local", name="Password Vault")
    server = Fido2Server(rp)
    
    try:
        credential_data = AttestedCredentialData(credential_data_bytes)
    except Exception as e:
        print(f"Failed to parse credential data: {e}")
        return False
        
    credentials = [credential_data]
    
    request_options, state = server.authenticate_begin(
        credentials=credentials,
        user_verification=UserVerificationRequirement.DISCOURAGED,
    )
    
    try:
        selection = client.get_assertion(request_options["publicKey"])
        
        # In fido2 >= 1.0, get_assertion returns AssertionSelection.
        # We call get_response(0) to get an AuthenticationResponse / AssertionResponse.
        result = selection.get_response(0)
        
        server.authenticate_complete(
            state,
            credentials,
            result
        )
        return True
    except Exception as e:
        print(f"FIDO2 verification failed: {e}")
        return False
