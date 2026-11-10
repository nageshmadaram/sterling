import React, { useRef, useState } from 'react';
import { ActivityIndicator, Button, KeyboardAvoidingView, Linking, Platform, Text, TextInput, View } from 'react-native';
import { useStore, useTheme } from '../store/useStore';
import { themeFor } from '../styles/theme';
import { loadOutbox, startRetryLoop, stopRetryLoop } from '../services/preferences';

export default function LoginGate({ children }: { children: React.ReactNode }) {
  const currentTheme = useTheme();
  const palette = themeFor(currentTheme);
  const token = useStore(s => s.authToken);
  const host = useStore(s => s.apiHost);
  const [server, setServer] = useState(host);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [challenge, setChallenge] = useState<{ticket:string; setup:boolean; secret:string; uri:string}|null>(null);
  const [code, setCode] = useState('');
  const [recovery, setRecovery] = useState<string[]>([]);
  const [confirmedSession, setConfirmedSession] = useState<{access_token:string;refresh_token:string}|null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const activateSession = (origin: string, session: {access_token:string;refresh_token:string}) => {
    useStore.getState().setApiHost(origin);
    useStore.getState().setSession(session.access_token, session.refresh_token || '');
    void loadOutbox().then(() => startRetryLoop());
    setPassword('');setCode('');setChallenge(null);setRecovery([]);setConfirmedSession(null);
  };
  const login = async () => {
    if (pending.current) return;
    const origin = server.trim().replace(/\/+$/, '');
    try {
      const url = new URL(origin);
      const local = ['localhost', '127.0.0.1', '10.0.2.2', '[::1]'].includes(url.hostname);
      if ((url.protocol !== 'https:' && !(local && url.protocol === 'http:')) ||
          url.username || url.password || url.search || url.hash || url.pathname !== '/') {
        throw new Error();
      }
    } catch {
      setError('Enter your Sterling HTTPS server address. Local emulator addresses may use HTTP.');
      return;
    }
    if (!challenge && (!username.trim() || !password)) { setError('Enter your username and password.'); return; }
    if (challenge && !code.trim()) { setError('Enter your authenticator code.'); return; }
    pending.current = true;
    setBusy(true);
    setError('');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 20_000);
    try {
      if (challenge) {
        const endpoint = challenge.setup ? '/api/v1/auth/mfa/enroll/confirm' : '/api/v1/auth/mfa/verify';
        const response = await fetch(`${origin}${endpoint}`, {
          method: 'POST', headers: {'Content-Type':'application/json'},
          body: JSON.stringify({challenge_token: challenge.ticket,code: code.trim()}), signal: controller.signal,
        });
        if (!response.ok) throw new Error('Authenticator code not accepted or challenge expired.');
        const result = await response.json();
        if (challenge.setup) {
          setConfirmedSession(result.session);
          setRecovery(result.recovery_codes);
        } else activateSession(origin, result);
        return;
      }
      const response = await fetch(`${origin}/api/v1/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ username: username.trim(), password }).toString(),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(response.status === 401 ? 'Username or password was not accepted.' : 'Sign-in is unavailable. Try again shortly.');
      const result = await response.json();
      if (result.requires_totp !== true || !result.challenge_token) throw new Error('Server did not require MFA. Login refused.');
      const next = {ticket: String(result.challenge_token),setup: Boolean(result.setup_required),secret: '',uri: ''};
      if (next.setup) {
        const setup = await fetch(`${origin}/api/v1/auth/mfa/enroll/start`, {
          method: 'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({challenge_token:next.ticket}),signal:controller.signal,
        });
        if (!setup.ok) throw new Error('Unable to configure authenticator.');
        const enrolled = await setup.json();
        next.secret = enrolled.secret;
        next.uri = enrolled.otpauth_uri;
      }
      setChallenge(next);setCode('');setPassword('');
    } catch (e) {
      setError(e instanceof Error && e.name !== 'AbortError' ? e.message : 'Connection timed out. Check the server address.');
    } finally {
      clearTimeout(timer);
      pending.current = false;
      setBusy(false);
    }
  };
  if (token) return <>{children}</>;
  const input = { color: palette.colors.textBright, borderColor: palette.colors.border, borderWidth: 1, padding: 12, marginVertical: 8, borderRadius: 6 };
  if (confirmedSession && recovery.length) return <View style={{flex:1,justifyContent:'center',padding:24,backgroundColor:palette.colors.background}}>
    <Text style={{color:palette.colors.textBright,fontSize:22}}>Save recovery codes</Text>
    <Text style={{color:palette.colors.textBright}}>Store these one-time codes offline. They will not be displayed again.</Text>
    <Text selectable style={{color:palette.colors.textBright,marginVertical:16}}>{recovery.join('\n')}</Text>
    <Button title="I've saved the codes" onPress={()=>activateSession(server.trim().replace(/\/+$/, ''), confirmedSession)} />
  </View>;
  return <KeyboardAvoidingView style={{ flex: 1, justifyContent: 'center', backgroundColor: palette.colors.background, padding: 24 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
    <View>
      <Text style={{ color: palette.colors.textBright, fontSize: 24, marginBottom: 20 }}>Sign in to Sterling</Text>
      <TextInput accessibilityLabel="Server address" placeholder="https://your-sterling-server" placeholderTextColor={palette.colors.textMuted} style={input} value={server} onChangeText={setServer} autoCapitalize="none" keyboardType="url" editable={!busy} />
      {!challenge ? <>
        <TextInput accessibilityLabel="Username" placeholder="Username" placeholderTextColor={palette.colors.textMuted} style={input} value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} editable={!busy}/>
        <TextInput accessibilityLabel="Password" placeholder="Password" placeholderTextColor={palette.colors.textMuted} style={input} value={password} onChangeText={setPassword} secureTextEntry editable={!busy} onSubmitEditing={login}/>
      </> : <>
        <Text style={{color:palette.colors.textBright,fontSize:18}}>{challenge.setup ? 'Add this key to your authenticator' : 'Verify your authenticator'}</Text>
        {challenge.setup && <>
          <Text selectable style={{color:palette.colors.textBright,marginVertical:12}}>{challenge.secret}</Text>
          <Button title="Open authenticator" onPress={()=>void Linking.openURL(challenge.uri).catch(()=>setError('Add the displayed key manually.'))}/>
        </>}
        <TextInput accessibilityLabel="Authenticator or recovery code" placeholder="6-digit code" placeholderTextColor={palette.colors.textMuted} style={input} value={code} onChangeText={setCode} keyboardType={challenge.setup?'number-pad':'default'} autoComplete="one-time-code" editable={!busy} maxLength={24}/>
        <Button title="Restart sign-in" onPress={()=>{setChallenge(null);setCode('');setPassword('');setError('');}}/>
      </>}
      {error ? <Text accessibilityRole="alert" style={{ color: palette.colors.red, marginVertical: 12 }}>{error}</Text> : null}
      {busy ? <ActivityIndicator /> : <Button title={challenge ? challenge.setup ? "Activate authenticator" : "Verify and sign in" : "Sign in"} onPress={login} />}
    </View>
  </KeyboardAvoidingView>;
}
