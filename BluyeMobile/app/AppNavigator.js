import { NavigationContainer, DarkTheme } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Text } from 'react-native';

import HomeScreen from '../screens/HomeScreen';
import DashboardScreen from '../screens/DashboardScreen';
import SystemScreen from '../screens/SystemScreen';
import LogsScreen from '../screens/LogsScreen';
import SettingsScreen from '../screens/SettingsScreen';
import { COLORS } from './theme';

const Tab = createBottomTabNavigator();

const theme = {
  ...DarkTheme,
  colors: {
    ...DarkTheme.colors,
    background: COLORS.background,
    card: COLORS.card,
    primary: COLORS.accent,
    text: COLORS.text,
    border: COLORS.border,
  },
};

const icons = {
  Home: '🏠',
  Dashboard: '📊',
  System: '🖥️',
  Logs: '📜',
  Settings: '⚙️',
};

export default function AppNavigator({ settings }) {
  return (
    <NavigationContainer theme={theme}>
      <Tab.Navigator
        screenOptions={({ route }) => ({
          headerTitle: 'Bluye Mobile v0.1',
          headerStyle: { backgroundColor: COLORS.card },
          headerTintColor: COLORS.accent,
          headerTitleStyle: { fontWeight: '700' },
          tabBarStyle: { backgroundColor: COLORS.card, borderTopColor: COLORS.border },
          tabBarActiveTintColor: COLORS.accent,
          tabBarInactiveTintColor: COLORS.muted,
          tabBarIcon: ({ color }) => (
            <Text style={{ color, fontSize: 18 }}>{icons[route.name]}</Text>
          ),
        })}
      >
        <Tab.Screen name="Home">
          {() => <HomeScreen settings={settings.value} />}
        </Tab.Screen>
        <Tab.Screen name="Dashboard">
          {() => <DashboardScreen settings={settings.value} />}
        </Tab.Screen>
        <Tab.Screen name="System">
          {() => <SystemScreen settings={settings.value} />}
        </Tab.Screen>
        <Tab.Screen name="Logs">
          {() => <LogsScreen settings={settings.value} />}
        </Tab.Screen>
        <Tab.Screen name="Settings">
          {() => <SettingsScreen settings={settings} />}
        </Tab.Screen>
      </Tab.Navigator>
    </NavigationContainer>
  );
}
